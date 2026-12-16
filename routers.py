from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from argon2.exceptions import VerifyMismatchError
from sqlalchemy import and_, select
from readiness import readiness
from models import User, Opportunity, Application, Completed, Item, database
from schemas import BoardMove, Credentials, Listing, Change
from services import current, hasher, token, check, commit, update, items

router=APIRouter(prefix="/api")
DB=Depends(database)
ME=Depends(current)

@router.post("/register",status_code=201)
def register(data:Credentials,db=DB):
    user=User(username=data.username.lower(),digest=hasher.hash(data.password))
    db.add(user)
    commit(db)
    return token(user)

@router.post("/login")
def login(data:Credentials,db=DB):
    user=db.scalar(select(User).filter_by(username=data.username.lower()))
    try:
        if user and hasher.verify(user.digest,data.password):
            return token(user)
    except VerifyMismatchError:
        pass
    raise HTTPException(401,"Incorrect username or password")

@router.get("/planner")
def planner(user=ME,db=DB):
    # One consistent snapshot, with progress scoped to the signed-in student.
    statement = (
        select(Opportunity, Application, Item, Completed.item)
        .outerjoin(Application, and_(Application.opportunity == Opportunity.id,
                                     Application.student == user.id))
        .outerjoin(Item, Item.opportunity == Opportunity.id)
        .outerjoin(Completed, and_(Completed.application == Application.id,
                                   Completed.item == Item.id))
        .order_by(Opportunity.deadline, Opportunity.id, Item.id)
    )
    grouped = {}
    for opportunity, application, document, checked in db.execute(statement):
        _, _, docs, done = grouped.setdefault(
            opportunity.id, (opportunity, application, [], set())
        )
        if document is not None:
            docs.append(document)
        if checked is not None:
            done.add(checked)

    result = []
    for o, app, docs, done in grouped.values():
        if o.discovery and o.discovery.get("archived") and not app:
            continue
        source=(o.discovery or {}).get("source", {})
        status=source.get("availability") or "unknown"
        if o.deadline < datetime.now(timezone.utc).date():
            status="expired"
        result.append(dict(id=o.id,title=o.title,description=o.description,deadline=o.deadline,
            imported=bool(o.import_key),changes=(o.discovery or {}).get("changes", []),
            started=bool(app and app.started),editable=o.owner==user.id,application=app.id if app else None,
            source_url=source.get("source_url"),review_status=source.get("review_status"),
            opportunity_status=status,
            university=source.get("university") or source.get("organization"),
            country=source.get("country"),
            funding=(source.get("evidence") or {}).get("funding") or source.get("funding_type"),
            last_checked_at=source.get("last_checked_at"),
            archived=bool((o.discovery or {}).get("archived")),
            ready=bool(app) and readiness(docs, done),
            documents=[dict(id=d.id,label=d.label,required=d.mandatory,done=d.id in done) for d in docs]))
    return dict(username=user.username,role=user.role,listings=result)

@router.post("/opportunities",status_code=201)
def create(data:Listing,user=ME,db=DB):
    check(user,"coordinator")
    return update(db,Opportunity(owner=user.id),data)

def owned(db,user,oid):
    check(user,"coordinator")
    row=db.get(Opportunity,oid,with_for_update=True)
    if not row or row.owner!=user.id:
        raise HTTPException(404,"Opportunity unavailable")
    return row

@router.put("/opportunities/{oid}")
def edit(oid:int,data:Listing,user=ME,db=DB):
    return update(db,owned(db,user,oid),data)

@router.delete("/opportunities/{oid}")
def remove(oid:int,user=ME,db=DB):
    row=owned(db,user,oid)
    if row.import_key:
        row.discovery={**row.discovery,"archived":True}
    else:
        db.delete(row)
    commit(db)

@router.post("/opportunities/{oid}/save",status_code=201)
def save(oid:int,user=ME,db=DB):
    check(user,"student")
    row=db.get(Opportunity, oid, with_for_update={"read": True})
    if not row or (row.discovery or {}).get("archived"):
        raise HTTPException(404,"Opportunity unavailable")
    app=Application(student=user.id,opportunity=oid)
    db.add(app)
    commit(db)
    return app.id

def personal(db,user,aid):
    check(user,"student")
    app=db.scalar(select(Application).filter_by(id=aid,student=user.id).with_for_update())
    if not app:
        raise HTTPException(404,"Application unavailable")
    return app

@router.delete("/applications/{aid}")
def discard(aid:int,user=ME,db=DB):
    db.delete(personal(db,user,aid))
    commit(db)

@router.put("/applications/{aid}/stage")
def move(aid:int,data:BoardMove,user=ME,db=DB):
    app=personal(db,user,aid)
    documents=items(db,app.opportunity)
    required={d.id for d in documents if d.mandatory}
    rows={r.item:r for r in db.scalars(select(Completed).filter_by(application=aid))}
    if required!=data.required or set(rows)!=data.checked:
        raise HTTPException(409,"Checklist changed. Refresh before moving.")
    if data.target=="ready":
        if not required:
            raise HTTPException(409,"Required documents are unconfirmed")
        if not readiness(documents, set(rows)):
            raise HTTPException(409, "Complete every required document before moving to Ready.")
    elif data.target=="todo":
        for row in rows.values():
            db.delete(row)
    elif required and required.issubset(rows):
        if data.reopen not in required:
            raise HTTPException(409,"Choose a required document to reopen")
        db.delete(rows[data.reopen])
    app.started=data.target=="started"
    commit(db)


@router.put("/applications/{aid}/{iid}")
def toggle(aid:int,iid:int,data:Change,user=ME,db=DB):
    app=personal(db,user,aid)
    item=db.get(Item,iid)
    if not item or item.opportunity!=app.opportunity:
        raise HTTPException(404,"Document unavailable")
    row=db.get(Completed,(aid,iid))
    if data.done and not row:
        db.add(Completed(application=aid,item=iid))
    elif row and not data.done:
        db.delete(row)
    commit(db)
