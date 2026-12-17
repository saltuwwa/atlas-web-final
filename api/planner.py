from collections import defaultdict
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from db.models import Opportunity, Application, Completed, Item, database
from api.schemas import BoardMove, Listing, Change
from api.services import current, check, commit, update, items

router=APIRouter(prefix="/api")
DB=Depends(database)
ME=Depends(current)

@router.get("/planner")
def planner(user=ME,db=DB):
    result=[]
    # Load the student's applications with the catalogue, even for unsaved programs.
    catalogue = (select(Opportunity, Application)
                 .outerjoin(Application, (Application.opportunity == Opportunity.id)
                            & (Application.student == user.id)
                            & Application.withdrawn_at.is_(None))
                 .order_by(Opportunity.deadline, Opportunity.id))
    rows = db.execute(catalogue).all()
    documents = defaultdict(list)
    for doc in db.scalars(select(Item).order_by(Item.opportunity, Item.id)):
        documents[doc.opportunity].append(doc)

    completed = defaultdict(set)
    progress = (select(Completed.application, Completed.item)
                .join(Application, Application.id == Completed.application)
                .where(Application.student == user.id))
    for aid, iid in db.execute(progress):
        completed[aid].add(iid)

    for o, app in rows:
        if o.discovery and o.discovery.get("archived") and not app:
            continue
        done = completed[app.id] if app else set()
        docs = documents[o.id]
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
            ready=bool(app) and (not o.import_key or any(d.mandatory for d in docs)) and readiness(docs,done),
            documents=[dict(id=d.id,label=d.label,required=d.mandatory,done=d.id in done) for d in docs]))
    return dict(username=user.username,name=user.name,role=user.role,listings=result)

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
    row=db.get(Opportunity,oid)
    if not row or (row.discovery or {}).get("archived"):
        raise HTTPException(404,"Opportunity unavailable")
    old=db.scalar(select(Application).filter_by(student=user.id,opportunity=oid).with_for_update())
    if old and old.withdrawn_at:
        old.withdrawn_at=None  # saving again restores the withdrawn application and its checklist
        commit(db)
        return old.id
    app=Application(student=user.id,opportunity=oid)
    db.add(app)
    commit(db)  # an active application already exists → UniqueConstraint → 409
    return app.id

def personal(db,user,aid,active=True):
    check(user,"student")
    app=db.scalar(select(Application).filter_by(id=aid,student=user.id).with_for_update())
    if not app:
        raise HTTPException(404,"Application unavailable")
    if active and app.withdrawn_at:
        raise HTTPException(409,"Application withdrawn. Save the program again to continue.")
    return app

@router.delete("/applications/{aid}")
def withdraw(aid:int,user=ME,db=DB):
    app=personal(db,user,aid,active=False)
    if app.withdrawn_at:
        raise HTTPException(409,"Application already withdrawn")
    app.withdrawn_at=datetime.now(timezone.utc)  # soft delete: checklist rows stay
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
        for iid in required-set(rows):
            db.add(Completed(application=aid,item=iid))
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
from api.readiness import readiness
