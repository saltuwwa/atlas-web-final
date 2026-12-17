"""Assemble local views. No database objects or conversation transcripts go to Bedrock."""

from typing import Literal
from sqlalchemy import select
from db.models import Application, Opportunity
from .db import Finding, Mission, Profile
from .domain import Student, now, schedule

PREFERENCES = {
    "style",
    "frequency",
    "instructions",
    "language",
    "timezone",
    "briefing_time",
    "daily_limit",
    "reminders",
    "excluded_countries",
    "format",
    "visa",
    "prep_days",
}
GOALS = {
    "goal",
    "long_term_goal",
    "period",
    "preferred_countries",
    "institutions",
    "interests",
    "funding_preference",
    "career",
}


def profile(db, student):
    row = db.get(Profile, student)
    return row.data if row else {}


def remember(db, uid, person, source, forget=None):
    row = db.get(Profile, uid, with_for_update=True)
    old = row.data if row else {}
    memory = dict(old.get("memory", {}))
    values = person.model_dump(mode="json")
    stamp = now().isoformat()
    for key, value in values.items():
        if old.get("profile", {}).get(key) == value:
            continue
        if value is None or value == "" or value == []:
            memory.pop(key, None)
            continue
        kind = (
            "goal"
            if key in GOALS
            else "preference"
            if key in PREFERENCES
            else "profile"
        )
        prev = memory.get(key, {})
        memory[key] = dict(
            kind=kind,
            source=source,
            confirmed=True,
            created=prev.get("created", stamp),
            updated=stamp,
            corrections=prev.get("corrections", -1) + 1,
        )
    memory.pop(forget, None)
    if not row:
        row = Profile(student=uid)
        db.add(row)
    row.data = {**old, "profile": values, "memory": memory, "draft": None}
    for m in db.scalars(select(Mission).filter_by(student=uid).with_for_update()):
        m.next_at = schedule(person)
        if forget in GOALS and forget in m.criteria:
            m.criteria = {**m.criteria, forget: values[forget]}
    return row


def build(db, uid, task: Literal["research", "brief", "mentor", "plan"]):
    settings = profile(db, uid)
    person = Student(**settings.get("profile", {}))
    result = {"student": person}
    if task in ("research", "mentor"):
        result["goals"] = db.scalars(
            select(Mission).filter_by(student=uid, active=True)
        ).all()
        result["dismissed"] = set(
            db.scalars(
                select(Finding.opportunity)
                .join(Mission)
                .where(Mission.student == uid, Finding.ignored)
            )
        )
    if task in ("mentor", "brief", "plan"):
        result["saved"] = list(
            db.execute(
                select(Application, Opportunity)
                .join(Opportunity, Application.opportunity == Opportunity.id)
                .where(Application.student == uid, Application.withdrawn_at.is_(None))
                .order_by(Opportunity.deadline)
            )
        )
        result["dates"] = settings.get("dates", {})
        result["dismissed_tasks"] = settings.get("dismissed_tasks", [])
    if task in ("mentor", "brief"):
        result["findings"] = db.scalars(
            select(Finding)
            .join(Mission)
            .where(Mission.student == uid, Finding.relevant, ~Finding.ignored)
        ).all()
    return result
