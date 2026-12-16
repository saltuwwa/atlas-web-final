"""Each event is committed after its operation. Findings and brief commit together."""

import os
import time
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from models import Opportunity, Application, Completed, Item, engine
from scraper.repository import snapshot
from .db import Finding, Mission, Run
from .domain import Criteria, eligibility, match, now, tasks, schedule
from .context import build
from .tools import Search, plan
from .sources import approved


def aware(value):
    return value if value.tzinfo else value.replace(tzinfo=now().tzinfo)


def finish(run, status, message):
    run.events = [
        *run.events,
        dict(at=now().isoformat(), message=message, status=status, operation="finish"),
    ]
    run.status, run.slot, run.finished = status, None, now()


def maximum():
    return int(os.getenv("SCOUT_MAX_SECONDS", "300"))


def claim(db, mission=None, manual=False):
    slot = str(mission.id) if mission else "catalogue"
    previous = db.scalar(select(Run).filter_by(slot=slot).with_for_update())
    if previous:
        if aware(previous.started) + timedelta(seconds=maximum() + 60) > now():
            return None
        finish(previous, "failed", "Previous worker stopped responding")
        db.flush()
    if mission:
        if not mission.active:
            return None
        if manual:
            latest = db.scalar(
                select(Run)
                .join(Mission)
                .where(Mission.student == mission.student)
                .order_by(Run.id.desc())
            )
            if latest and (now() - aware(latest.started)).total_seconds() < 30:
                return None
    run = Run(
        slot=slot,
        mission=mission.id if mission else None,
        started=now(),
        status="running",
    )
    db.add(run)
    db.flush()
    return run.id


def roadmap(db, student, context=None):
    settings = context or build(db, student, "plan")
    person = settings["student"]
    result = []
    for app, o in settings["saved"]:
        source = (o.discovery or {}).get("source")
        if not source or not approved(snapshot(source)):
            continue
        done = set(db.scalars(select(Completed.item).filter_by(application=app.id)))
        proof = {
            d["document_name"]: d["original_source_text"]
            for d in source.get("documents") or []
            if d["is_required"]
        }
        docs = [
            dict(
                label=i.label,
                id=i.id,
                mandatory=i.label in proof,
                done=i.id in done,
                excerpt=proof.get(i.label),
            )
            for i in db.scalars(select(Item).filter_by(opportunity=o.id))
            if i.mandatory
        ]
        if not docs and app.id in settings["dismissed_tasks"]:
            continue
        for task in tasks(
            person, o.deadline, docs, settings.get("dates", {}).get(str(app.id), {})
        ):
            result.append(
                dict(
                    **task,
                    title=o.title,
                    application=app.id,
                    opportunity=o.id,
                    deadline=o.deadline.isoformat(),
                    url=source["source_url"],
                )
            )
    return sorted(result, key=lambda t: (t["done"], t["start"]))


def evaluate_row(person, criteria, row, saved):
    a = snapshot(row.discovery["source"])
    if not approved(a):
        raise ValueError("Unapproved provider")
    today = now().date()
    state = (
        "expired"
        if row.deadline < today
        else "closed"
        if a.availability == "closed"
        else "upcoming"
        if a.application_open_date and a.application_open_date > today
        else a.availability or "unconfirmed"
    )
    ranking = match(criteria, person, a)
    if not saved and (
        not ranking or state in ("expired", "closed") or row.discovery.get("archived")
    ):
        return None
    assessment = eligibility(person, a)
    if assessment["status"] == "not_eligible" and not saved:
        return None
    return dict(
        title=row.title,
        deadline=row.deadline.isoformat(),
        status=state,
        institution=a.organization,
        country=a.country,
        funding=a.evidence.get("funding") or a.funding_type,
        url=str(a.source_url),
        checked=a.last_checked_at.isoformat(),
        evidence=a.evidence,
        eligibility=assessment,
        archived=bool(row.discovery.get("archived")),
        **(ranking or dict(why=["Saved application"], preferences=[])),
    )


def record(db, run_id, message, operation="catalogue"):
    run = db.get(Run, run_id, populate_existing=True, with_for_update=True)
    if not run or not run.slot:
        db.rollback()
        return False
    run.events = [
        *run.events,
        dict(
            at=now().isoformat(),
            message=message,
            status="completed",
            operation=operation,
        ),
    ]
    db.commit()
    return True


def fail(run_id, exc):
    with Session(engine) as db, db.begin():
        run = db.get(Run, run_id, with_for_update=True)
        if run and run.slot:
            finish(
                run,
                "failed",
                "Check failed ("
                + type(exc).__name__
                + "). Retry or check source configuration.",
            )


def execute(run_id):
    try:
        with Session(engine, expire_on_commit=False) as db:
            research(db, run_id)
    except Exception as exc:
        fail(run_id, exc)


def research(db, run_id):
    end = time.monotonic() + maximum()
    run = db.get(Run, run_id)
    if not run or not run.slot:
        return
    mission = db.get(Mission, run.mission)
    context = build(db, mission.student, "research")
    person = context["student"]
    c = Criteria(**mission.criteria)
    if not record(
        db, run_id, "Loaded profile and reviewed mission criteria", "context"
    ):
        return
    tools = plan(c)
    if not record(
        db,
        run_id,
        "Selected catalogue filters: " + ", ".join(f.__name__ for f in tools),
        "selection",
    ):
        return
    saved = set(
        db.scalars(select(Application.opportunity).filter_by(student=mission.student))
    )
    previous = {
        f.opportunity: f
        for f in db.scalars(select(Finding).filter_by(mission=mission.id))
    }
    query = (
        select(Opportunity)
        .where(Opportunity.import_key.is_not(None))
        .order_by(Opportunity.id)
    )
    rows = db.scalars(query).all()
    if not record(db, run_id, f"Loaded {len(rows)} shared catalogue records"):
        return
    found, rejected, sources, stale = {}, 0, set(), set()
    for o in rows:
        if time.monotonic() > end:
            raise TimeoutError()
        try:
            source = o.discovery["source"]
            request = Search(criteria=c, category=source["opportunity_type"])
            if o.id in context["dismissed"]:
                continue
            if o.id not in saved and not any(tool(request) for tool in tools):
                stale.add(o.id)
                continue
            item = evaluate_row(person, c, o, o.id in saved)
            if not item and o.id in previous:
                stale.add(o.id)
            sources.add(source["source_name"])
            if item:
                found[o.id] = item
        except (ValueError, KeyError, TypeError):
            rejected += 1
    if not record(
        db,
        run_id,
        f"Compared requirements across {len(sources)} sources. Skipped {rejected} invalid records",
        "eligibility",
    ):
        return
    mission = db.get(Mission, mission.id, populate_existing=True, with_for_update=True)
    if not mission or not mission.active:
        return
    run = db.get(Run, run_id, populate_existing=True, with_for_update=True)
    if not run or not run.slot:
        return
    new, changes = [], []
    # Lock in the same order as decisions and profile changes.
    previous = {
        f.opportunity: f
        for f in db.scalars(
            select(Finding)
            .filter_by(mission=mission.id)
            .execution_options(populate_existing=True)
            .with_for_update()
        )
    }
    for oid in stale.intersection(previous):
        previous[oid].relevant = False
    for oid, item in found.items():
        old = previous.get(oid)
        if not old:
            db.add(Finding(mission=mission.id, opportunity=oid, snapshot=item))
            new.append(oid)
            continue
        delta = {
            k: dict(before=old.snapshot.get(k), after=item[k])
            for k in ("deadline", "status", "funding", "evidence", "archived")
            if old.snapshot.get(k) != item[k]
        }
        before = old.snapshot["eligibility"]["status"]
        after = item["eligibility"]["status"]
        if before != after:
            delta["eligibility"] = dict(before=before, after=after)
        old.snapshot, old.relevant = item, True
        if delta and not old.ignored:
            old.change, old.unread = delta, True
            changes.append(dict(id=oid, fields=delta))
    todo = [t for t in roadmap(db, mission.student) if not t["done"]]
    latest = db.scalar(
        select(Run)
        .where(Run.mission.is_(None), Run.status != "running")
        .order_by(Run.id.desc())
    )
    incomplete = latest and latest.status != "completed"
    run.brief = dict(
        checked=len(rows),
        sources=sorted(sources),
        new=new,
        changes=changes,
        catalogue_status=latest.status if latest else "local",
        next_task=todo[0] if todo else None,
        rejected=rejected,
    )
    mission.last_at, mission.next_at = now(), schedule(person)
    message = f"Updated preparation plan. {len(new)} new, {len(changes)} changed"
    if incomplete:
        message += ". Last catalogue refresh incomplete. Check source dates."
    finish(run, "partial" if rejected or incomplete else "completed", message)
    db.commit()
