"""Controlled tool registry and planner for one bounded Atlas research run.

The LLM (or the rule-based fallback) may only *propose* actions by name. Python
validates every proposal against this registry: unknown tools, invalid input,
write permissions and budget overruns are rejected and logged as activity.
Tools are read-only. Persisting findings, the brief and the schedule happens in
fixed engine stages, never through a model-selected tool.
"""

import os
import time
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Callable, Literal

from pydantic import BaseModel, Field, ValidationError

from .domain import Criteria, Student, now
from .tools import Search, plan as category_filters

STAGES = (
    "LOAD_CONTEXT",
    "REVIEW_GOALS",
    "IDENTIFY_INFORMATION_GAPS",
    "PLAN_ACTIONS",
    "SELECT_TOOLS",
    "EXECUTE_TOOLS",
    "VERIFY_RESULTS",
    "UPDATE_MEMORY",
    "UPDATE_RECOMMENDATIONS",
    "GENERATE_BRIEF",
    "SCHEDULE_NEXT_RUN",
)


class Strict(BaseModel, extra="forbid"):
    pass


class SearchInput(Strict):
    category: Literal["any", "research", "scholarship"] = "any"


class SearchOutput(Strict):
    candidates: int
    skipped_by_category: int


class Empty(Strict):
    pass


class CompareOutput(Strict):
    matched: int
    sources: list[str]
    rejected: int


class DeadlineInput(Strict):
    days: int = Field(30, ge=1, le=120)


class Listing(Strict):
    items: list[dict] = []


@dataclass
class Workspace:
    """Isolated state of one student's run. Holds no credentials."""

    db: object
    uid: int
    mission: object
    person: Student
    criteria: Criteria
    context: dict
    rows: list = field(default_factory=list)
    saved: set = field(default_factory=set)
    previous: dict = field(default_factory=dict)
    candidates: list = field(default_factory=list)
    found: dict = field(default_factory=dict)
    stale: set = field(default_factory=set)
    sources: set = field(default_factory=set)
    rejected: int = 0
    notes: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    input: type[BaseModel]
    output: type[BaseModel]
    run: Callable
    permission: Literal["read"] = "read"
    timeout: float = 60.0
    required: bool = False


def _search(ws: Workspace, data: SearchInput):
    filters = category_filters(ws.criteria)
    skipped = 0
    ws.candidates = []
    for o in ws.rows:
        source = (o.discovery or {}).get("source") or {}
        if o.id in ws.context["dismissed"]:
            continue
        kind = source.get("opportunity_type", "")
        try:
            request = Search(criteria=ws.criteria, category=kind[:60])
        except ValidationError:
            ws.rejected += 1
            continue
        if o.id in ws.saved:
            ws.candidates.append(o)
        elif not any(f(request) for f in filters):
            # Outside the student's mission criteria: earlier findings retire.
            ws.stale.add(o.id)
        elif data.category == "any" or kind.startswith(data.category):
            ws.candidates.append(o)
        else:
            # Narrowed only by this run's plan: keep earlier findings untouched.
            skipped += 1
    return SearchOutput(candidates=len(ws.candidates), skipped_by_category=skipped)


def _compare(ws: Workspace, _: Empty):
    from .engine import evaluate_row

    if not ws.candidates:
        _search(ws, SearchInput())
    for o in ws.candidates:
        try:
            item = evaluate_row(ws.person, ws.criteria, o, o.id in ws.saved)
            ws.sources.add(o.discovery["source"]["source_name"])
        except (ValueError, KeyError, TypeError):
            ws.rejected += 1
            continue
        if item:
            ws.found[o.id] = item
        elif o.id in ws.previous:
            ws.stale.add(o.id)
    return CompareOutput(
        matched=len(ws.found), sources=sorted(ws.sources), rejected=ws.rejected
    )


def _newly_eligible(ws: Workspace, _: Empty):
    items = []
    for oid, item in ws.found.items():
        old = ws.previous.get(oid)
        if not old:
            continue
        before = old.snapshot.get("eligibility", {}).get("status")
        after = item["eligibility"]["status"]
        if before in ("missing_qualifications", "not_eligible") and after in (
            "needs_verification",
            "meets_known_requirements",
        ):
            items.append(dict(id=oid, title=item["title"], before=before, after=after))
    ws.notes["newly_eligible"] = items
    return Listing(items=items)


def _deadline_changes(ws: Workspace, _: Empty):
    items = [
        dict(
            id=oid,
            title=item["title"],
            before=ws.previous[oid].snapshot.get("deadline"),
            after=item["deadline"],
        )
        for oid, item in ws.found.items()
        if oid in ws.previous
        and ws.previous[oid].snapshot.get("deadline") != item["deadline"]
    ]
    ws.notes["deadline_changes"] = items
    return Listing(items=items)


def _deadlines(ws: Workspace, data: DeadlineInput):
    today = now().date()
    horizon = today + timedelta(days=data.days)
    items = [
        dict(title=o.title, deadline=o.deadline.isoformat(), days=(o.deadline - today).days)
        for _, o in ws.context.get("saved", [])
        if today <= o.deadline <= horizon
    ]
    ws.notes["upcoming_deadlines"] = items
    return Listing(items=items)


def _urgent(ws: Workspace, _: Empty):
    from .engine import roadmap

    items = [
        dict(label=t["label"], title=t["title"], start=t["start"], slack=t["slack"])
        for t in roadmap(ws.db, ws.uid)
        if not t["done"] and t["priority"] == "urgent"
    ]
    ws.notes["urgent_tasks"] = items
    return Listing(items=items)


REGISTRY: dict[str, Tool] = {
    t.name: t
    for t in (
        Tool(
            "search_opportunity_catalogue",
            "Select candidate records from the shared verified catalogue by category.",
            SearchInput,
            SearchOutput,
            _search,
            required=True,
        ),
        Tool(
            "compare_eligibility",
            "Compare candidates with the student's goals and confirmed qualifications.",
            Empty,
            CompareOutput,
            _compare,
            required=True,
        ),
        Tool(
            "find_newly_eligible_programs",
            "List programmes whose eligibility improved since the previous run.",
            Empty,
            Listing,
            _newly_eligible,
        ),
        Tool(
            "detect_deadline_changes",
            "List previously recommended programmes whose official deadline changed.",
            Empty,
            Listing,
            _deadline_changes,
        ),
        Tool(
            "get_upcoming_deadlines",
            "List saved applications with deadlines inside a window of days.",
            DeadlineInput,
            Listing,
            _deadlines,
        ),
        Tool(
            "identify_urgent_tasks",
            "List preparation tasks whose start date leaves three days or less.",
            Empty,
            Listing,
            _urgent,
        ),
    )
}


class Action(BaseModel, extra="forbid"):
    tool: str = Field(max_length=60)
    input: dict = {}
    reason: str = Field("", max_length=200)


class Proposal(BaseModel, extra="forbid"):
    actions: list[Action] = Field(max_length=12)


def gaps(ws: Workspace) -> list[str]:
    p = ws.person
    result = []
    if not p.nationality:
        result.append("citizenship unknown: eligibility by country stays unverified")
    if not p.degree_level:
        result.append("academic level unknown")
    if p.ielts_score is None and p.toefl_score is None:
        result.append("no English test score on file")
    if p.gpa is None:
        result.append("GPA unknown")
    if not (ws.criteria.interests or p.interests or p.field):
        result.append("no academic interests on file")
    if not ws.previous:
        result.append("first run for this goal")
    return result


def rules(ws: Workspace, missing: list[str]) -> Proposal:
    """Deterministic plan used when Bedrock is disabled or its proposal is invalid."""
    category = (
        "research"
        if ws.criteria.kind == "research"
        else "scholarship"
        if ws.criteria.kind == "scholarship"
        else "any"
    )
    actions = [
        Action(tool="search_opportunity_catalogue", input=dict(category=category),
               reason="Start from the shared verified catalogue."),
        Action(tool="compare_eligibility", reason="Rank candidates against the goal."),
    ]
    if ws.previous:
        actions += [
            Action(tool="detect_deadline_changes", reason="Earlier findings exist."),
            Action(tool="find_newly_eligible_programs", reason="Profile may have changed."),
        ]
    if ws.context.get("saved"):
        actions += [
            Action(tool="get_upcoming_deadlines", input=dict(days=30),
                   reason="Saved applications exist."),
            Action(tool="identify_urgent_tasks", reason="Check preparation slack."),
        ]
    return Proposal(actions=actions)


def validate(proposal: Proposal):
    """Return (accepted, rejected). Python is the only authority on what runs."""
    limit = int(os.getenv("SCOUT_MAX_TOOL_CALLS", "8"))
    steps = int(os.getenv("SCOUT_MAX_STEPS", "10"))
    accepted, rejected, seen = [], [], set()
    for action in proposal.actions[steps:]:
        rejected.append(dict(tool=action.tool[:60], reason="planning step budget"))
    for action in proposal.actions[:steps]:
        tool = REGISTRY.get(action.tool)
        if not tool:
            rejected.append(dict(tool=action.tool[:60], reason="unknown tool"))
            continue
        if tool.permission != "read":
            rejected.append(dict(tool=tool.name, reason="requires student approval"))
            continue
        try:
            data = tool.input.model_validate(action.input)
        except ValidationError:
            rejected.append(dict(tool=tool.name, reason="invalid input"))
            continue
        if tool.name in seen:
            continue
        if len(accepted) >= limit:
            rejected.append(dict(tool=tool.name, reason="tool-call budget"))
            continue
        seen.add(tool.name)
        accepted.append((tool, data))
    # The core comparison always runs, in a safe order, whatever was proposed.
    for name in ("compare_eligibility", "search_opportunity_catalogue"):
        if name not in seen:
            tool = REGISTRY[name]
            accepted.insert(0, (tool, tool.input()))
    order = {n: i for i, n in enumerate(REGISTRY)}
    accepted.sort(key=lambda pair: order[pair[0].name])
    return accepted, rejected


def call(tool: Tool, data: BaseModel, ws: Workspace, deadline: float):
    if time.monotonic() > deadline:
        raise TimeoutError("run duration limit")
    started = time.monotonic()
    result = tool.output.model_validate(tool.run(ws, data))
    elapsed = time.monotonic() - started
    if elapsed > tool.timeout:
        raise TimeoutError(tool.name)
    return result, round(elapsed, 3)


def summary(ws: Workspace, missing: list[str]) -> str:
    """Planner input: goal criteria and gap labels only, no personal identifiers."""
    import json

    return json.dumps(
        dict(
            criteria=ws.criteria.model_dump(exclude={"tools"}),
            gaps=missing,
            has_previous_findings=bool(ws.previous),
            saved_applications=len(ws.context.get("saved", [])),
            tools={n: t.description for n, t in REGISTRY.items()},
        ),
        ensure_ascii=False,
    )
