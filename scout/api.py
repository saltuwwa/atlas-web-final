from datetime import date
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import select
from pydantic import ValidationError

from db.models import Application, Opportunity, Item, User, database
from api.services import current, check, commit
from scraper.repository import snapshot
from .db import Profile, Mission, Run, Finding
from .domain import Data, Student, Goal, MissionInput, eligibility, now, schedule
from .engine import claim, execute, finish, roadmap
from .context import build, profile, remember
from .provider import Bedrock
from .mentor import answer, plan as next_steps
from .sources import approved

router = APIRouter(prefix="/api")


def student(user=Depends(current)):
    check(user, "student")
    return user.id


ME, DB = Depends(student), Depends(database)


@router.post("/scout/ask")
def ask(data: Goal, uid=ME, db=DB):
    return answer(db, uid, data.goal)


def require(value):
    if value is None:
        raise HTTPException(404, "Record unavailable")
    return value


def own(db, uid, mid):
    return require(
        db.scalar(select(Mission).filter_by(student=uid, id=mid).with_for_update())
    )


def save_settings(db, uid, **fields):
    db.get(User, uid, with_for_update=True)
    row = db.get(Profile, uid, populate_existing=True)
    if not row:
        row = Profile(student=uid, data={})
        db.add(row)
    row.data = {**row.data, **fields}
    commit(db)


@router.get("/profile")
def read_profile(uid=ME, db=DB):
    return profile(db, uid)


def recheck(db, uid, background):
    for m in db.scalars(select(Mission).filter_by(student=uid, active=True)):
        prior = db.scalar(select(Run).filter_by(slot=str(m.id)).with_for_update())
        if prior:
            finish(prior, "cancelled", "Profile changed. Starting a fresh comparison.")
            db.flush()
        rid = claim(db, m)
        if rid:
            background.add_task(execute, rid)


@router.patch("/profile")
def edit_profile(data: Student, background: BackgroundTasks, uid=ME, db=DB):
    db.get(User, uid, with_for_update=True)
    old = profile(db, uid).get("profile", {})
    try:
        parsed = Student(**{**old, **data.model_dump(exclude_unset=True)})
    except ValidationError:
        raise HTTPException(422, "Check values and GPA scale")
    remember(db, uid, parsed, "Profile")
    recheck(db, uid, background)
    commit(db)
    return parsed


@router.delete("/profile/memory/{key}")
def forget(key: str, background: BackgroundTasks, uid=ME, db=DB):
    db.get(User, uid, with_for_update=True)
    values = dict(profile(db, uid).get("profile", {}))
    if key not in values:
        raise HTTPException(404, "Memory unavailable")
    values.pop(key)
    remember(db, uid, Student(**values), "Profile", key)
    for f in db.scalars(select(Finding).join(Mission).where(Mission.student == uid)):
        # Preserve explicit dismissal and public evidence, remove personalised text.
        f.relevant = f.ignored
        f.snapshot = {**f.snapshot,"why":[],"preferences":[],
                      "eligibility":{"status":"needs_verification","unknown":[],"matched":[],"missing":[],"excluded":[]}}
        f.change = {}
    for run in db.scalars(history(uid)):
        run.brief = {**run.brief,"next_task":None}
    recheck(db, uid, background)
    commit(db)


class Setup(Data):
    profile: Student
    mission: MissionInput


@router.post("/scout/onboard", status_code=202)
def onboard(data: Setup, background: BackgroundTasks, uid=ME, db=DB):
    db.get(User, uid, with_for_update=True)
    if db.scalar(select(Mission).filter_by(student=uid)):
        raise HTTPException(409, "Already started. Open Atlas.")
    remember(db, uid, data.profile, "Onboarding")
    row = Mission(
        student=uid,
        created=now(),
        next_at=schedule(data.profile),
        **data.mission.model_dump(),
    )
    db.add(row)
    db.flush()
    rid = claim(db, row)
    commit(db)
    background.add_task(execute, rid)
    return {"id": rid}


class Draft(Data):
    step: int
    profile: Student


@router.put("/profile/draft")
def save_draft(data: Draft, uid=ME, db=DB):
    save_settings(db, uid, draft=data.model_dump(mode="json", exclude_unset=True))


@router.post("/scout/interpret-goal")
def interpret_goal(data: Goal, uid=ME):
    parsed, mode = Bedrock().interpret_goal(data.goal)
    return dict(**parsed.model_dump(), mode=mode)


def describe(db, m):
    items = db.scalars(
        select(Finding).filter_by(mission=m.id, ignored=False, relevant=True)
    ).all()
    return dict(
        id=m.id,
        title=m.title,
        goal=m.goal,
        criteria=m.criteria,
        active=m.active,
        created=m.created,
        last_at=m.last_at,
        next_at=m.next_at
        if m.active
        and profile(db, m.student).get("profile", {}).get("frequency") != "manual"
        else None,
        discoveries=len(items),
        unread=sum(f.unread for f in items),
    )


@router.get("/scout/missions")
def missions(uid=ME, db=DB):
    return [
        describe(db, m)
        for m in db.scalars(
            select(Mission).filter_by(student=uid).order_by(Mission.id.desc())
        )
    ]


@router.get("/scout/missions/{mid}")
def mission(mid: int, uid=ME, db=DB):
    return describe(db, own(db, uid, mid))


@router.post("/scout/missions", status_code=201)
def create(data: MissionInput, uid=ME, db=DB):
    row = Mission(
        student=uid,
        created=now(),
        next_at=schedule(Student(**profile(db, uid).get("profile", {}))),
        **data.model_dump(),
    )
    db.add(row)
    commit(db)
    return describe(db, row)


class Edit(Data):
    title: str | None = None
    goal: str | None = None
    criteria: dict | None = None


@router.patch("/scout/missions/{mid}")
def update(mid: int, data: Edit, uid=ME, db=DB):
    row = own(db, uid, mid)
    if db.scalar(select(Run).filter_by(slot=str(mid))):
        raise HTTPException(409, "Wait for the current check")
    try:
        values = MissionInput(
            **{
                **{k: getattr(row, k) for k in MissionInput.model_fields},
                **data.model_dump(exclude_unset=True),
            }
        )
    except ValidationError:
        raise HTTPException(422, "Check mission fields")
    for k, v in values.model_dump().items():
        setattr(row, k, v)
    commit(db)
    return describe(db, row)


@router.delete("/scout/missions/{mid}")
def delete(mid: int, uid=ME, db=DB):
    db.delete(own(db, uid, mid))
    commit(db)


@router.post("/scout/missions/{mid}/pause")
def pause(mid: int, uid=ME, db=DB):
    row = own(db, uid, mid)
    row.active = False
    run = db.scalar(select(Run).filter_by(slot=str(mid)).with_for_update())
    if run:
        finish(run, "cancelled", "Paused by student")
    commit(db)


@router.post("/scout/missions/{mid}/resume")
def resume(mid: int, uid=ME, db=DB):
    row = own(db, uid, mid)
    row.active = True
    row.next_at = schedule(Student(**profile(db, uid).get("profile", {})))
    commit(db)


@router.post("/scout/missions/{mid}/run", status_code=202)
def start(mid: int, background: BackgroundTasks, uid=ME, db=DB):
    db.get(User, uid, with_for_update=True)
    rid = claim(db, own(db, uid, mid), manual=True)
    if not rid:
        raise HTTPException(
            429, "Resume paused missions or wait 30 seconds between checks."
        )
    commit(db)
    background.add_task(execute, rid)
    return {"id": rid}


def history(uid):
    return (
        select(Run).join(Mission).where(Mission.student == uid).order_by(Run.id.desc())
    )


@router.get("/scout/runs")
def runs(uid=ME, db=DB):
    return db.scalars(history(uid).limit(50)).all()


@router.get("/scout/runs/{rid}")
def run(rid: int, uid=ME, db=DB):
    return require(db.scalar(history(uid).where(Run.id == rid)))


@router.get("/scout/runs/{rid}/activity")
def activity(rid: int, uid=ME, db=DB):
    return run(rid, uid, db).events


@router.get("/scout/findings")
def findings(uid=ME, db=DB):
    return [
        dict(
            **f.snapshot,
            id=f.opportunity,
            mission=f.mission,
            ignored=f.ignored,
            unread=f.unread,
            change=f.change,
        )
        for f in db.scalars(
            select(Finding)
            .join(Mission)
            .where(Mission.student == uid, Finding.relevant)
        )
    ]


class Decision(Data):
    ignored: bool = False


@router.patch("/scout/findings/{mid}/{oid}")
def decide(mid: int, oid: int, data: Decision, uid=ME, db=DB):
    own(db, uid, mid)
    row = require(db.get(Finding, (mid, oid), with_for_update=True))
    for sibling in db.scalars(select(Finding).join(Mission).where(
            Mission.student==uid, Finding.opportunity==row.opportunity)):
        sibling.unread, sibling.ignored = False, data.ignored
    commit(db)


@router.get("/scout/professors")
def professors(institution: str, topic: str, uid=ME):
    """Researchers at a university publishing on a topic (OpenAlex). Read-only."""
    import httpx
    from .professors import search

    try:
        return search(institution[:120], topic[:120])
    except LookupError as exc:
        raise HTTPException(404, str(exc))
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    except httpx.HTTPError:
        raise HTTPException(502, "The research index is not answering right now. Try again in a minute.")


@router.post("/opportunities/{oid}/verify")
def verify(oid: int, uid=ME, db=DB):
    """Re-read the official page now and report what still matches."""
    from .verify import check

    o = require(db.get(Opportunity, oid, with_for_update=True))
    try:
        result = check(db, o)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    commit(db)
    return result


@router.get("/opportunities/{oid}/eligibility")
def assess(oid: int, uid=ME, db=DB):
    o = require(db.get(Opportunity, oid))
    if not o.discovery or not approved(snapshot(o.discovery["source"])):
        return {"status": "needs_verification"}
    a = snapshot(o.discovery["source"])
    return {
        **eligibility(Student(**profile(db, uid).get("profile", {})), a),
        "evidence": a.evidence,
    }


@router.get("/roadmap")
def plan(uid=ME, db=DB):
    return roadmap(db, uid)


class Adjustment(Data):
    start: date | None


@router.patch("/roadmap/{aid}/{iid}")
def adjust(aid: int, iid: int, data: Adjustment, uid=ME, db=DB):
    app = require(db.scalar(select(Application).filter_by(id=aid, student=uid)))
    if iid:
        require(db.scalar(select(Item).filter_by(id=iid, opportunity=app.opportunity)))
    dates = profile(db, uid).get("dates", {})
    group = dates.setdefault(str(aid), {})
    if data.start:
        group[str(iid)] = data.start.isoformat()
    else:
        group.pop(str(iid), None)
    save_settings(db, uid, dates=dates)


@router.post("/roadmap/{aid}/dismiss")
def dismiss_optional(aid:int,uid=ME,db=DB):
    require(db.scalar(select(Application).filter_by(id=aid,student=uid)))
    dismissed = set(profile(db,uid).get("dismissed_tasks",[]))
    dismissed.add(aid)
    save_settings(db,uid,dismissed_tasks=sorted(dismissed))


def live(f):
    """A recommendation only while the official page has not closed it."""
    return f.get("status") not in ("closed", "expired") and str(f["deadline"])[:10] >= now().date().isoformat()


@router.get("/today")
@router.get("/scout/brief")
def today(uid=ME, db=DB):
    ctx = build(db, uid, "brief")
    person = ctx["student"]
    pending = [
        f for f in findings(uid, db)
        if f["unread"] and not f["ignored"] and live(f)
    ]
    pending.sort(key=lambda f: (not f["change"], -len(f["why"]), f["deadline"]))
    seen = {}
    for finding in pending:
        seen.setdefault(finding["id"], finding)
    pending = list(seen.values())
    deadlines = [
        dict(
            title=o.title,
            deadline=o.deadline,
            days=(o.deadline - now().date()).days,
            reminder=(o.deadline - now().date()).days in person.reminders,
        )
        for app, o in ctx["saved"]
        if o.deadline >= now().date()
    ]
    latest = db.scalar(history(uid).where(Run.status.in_(["completed", "partial"])))
    tasks = roadmap(db, uid, ctx)
    return dict(
        last=latest,
        brief=next_steps(db, uid, ctx, tasks),
        updates=pending[: person.daily_limit],
        tasks=tasks,
        unread=len(pending),
        changed=sum(bool(f["change"]) for f in pending),
        deadlines=deadlines,
        missions=missions(uid, db),
    )
