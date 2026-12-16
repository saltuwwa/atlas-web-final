"""Read-only, evidence-linked replies. The browser confirms writes via normal APIs."""

import re
from datetime import date

from sqlalchemy import select
from db.models import Opportunity
from scraper.repository import snapshot
from .context import build
from .engine import roadmap
from .domain import eligibility, interpret, now
from .sources import approved


def closes(days):
    return "closes today" if days == 0 else "closes tomorrow" if days == 1 else f"closes in {days} days"


def plan(db, uid, ctx=None, tasks=None):
    """Up to three concrete next steps, most urgent first. Deterministic: no LLM."""
    ctx = ctx or build(db, uid, "mentor")
    p, today = ctx["student"], now().date()
    tasks = [t for t in (tasks if tasks is not None else roadmap(db, uid, ctx)) if not t["done"]]
    steps = []
    planned = {t["opportunity"] for t in tasks}
    for _, o in ctx["saved"]:
        days = (o.deadline - today).days
        if 0 <= days <= 14 and o.id not in planned:
            steps.append(dict(kind="deadline", text="Submit " + o.title, detail=closes(days).capitalize(),
                              url=((o.discovery or {}).get("source") or {}).get("source_url"),
                              opportunity=o.id, urgent=days <= 3))
            break
    if tasks:
        t = tasks[0]
        days = (date.fromisoformat(t["deadline"]) - today).days
        start = date.fromisoformat(t["start"][:10])
        steps.append(dict(kind="task", text=f"{t['label']} for {t['title']}",
                          detail=("Start today" if start <= today else f"Start by {start.day} {start:%b}")
                          + ", application " + closes(days),
                          url=t["url"], urgent=t["priority"] == "urgent"))
    entries = [(f, f.snapshot) for f in ctx["findings"]]
    missing = [k for k in ("nationality", "degree_level") if not getattr(p, k)]
    if missing:
        unsure = sum(s["eligibility"]["status"] != "meets_known_requirements" for _, s in entries)
        steps.append(dict(kind="profile", fields=missing,
                          text="Tell me your " + " and ".join(
                              "citizenship" if k == "nationality" else "study level" for k in missing),
                          detail=f"I can then confirm eligibility for {unsure} matches" if unsure
                          else "So I can check eligibility for you"))
    saved = {o.id for _, o in ctx["saved"]}
    rank = {"meets_known_requirements": 0, "needs_verification": 1}
    open_ = [(f, s) for f, s in entries if f.opportunity not in saved
             and date.fromisoformat(s["deadline"][:10]) >= today and not s.get("archived")
             and s.get("status") not in ("closed", "expired")]
    open_.sort(key=lambda x: (rank.get(x[1]["eligibility"]["status"], 2), x[1]["deadline"], -len(x[1]["why"])))
    seen = set()
    for f, s in open_:
        if len(steps) >= 3:
            break
        if f.opportunity in seen:
            continue
        seen.add(f.opportunity)
        days = (date.fromisoformat(s["deadline"][:10]) - today).days
        steps.append(dict(kind="save", text="Save " + s["title"],
                          detail=", ".join(x for x in [s.get("institution"), closes(days)] if x),
                          url=s["url"], opportunity=f.opportunity, mission=f.mission, urgent=days <= 7))
    if not steps:
        steps.append(dict(kind="goal", text="Tell me what you are looking for",
                          detail="I will search official pages and bring back matches"))
    return steps[:3]


def ai(question, p, entries, steps):
    """A short, grounded reply from the LLM. Facts come only from the student's own data."""
    import json
    from .provider import Bedrock

    context = dict(
        question=question[:500],
        today=now().date().isoformat(),
        student={k: v for k, v in p.model_dump().items()
                 if k in ("degree_level", "field", "university", "nationality", "ielts_score",
                          "gpa", "gpa_scale", "preferred_countries", "interests", "documents") and v},
        matches=[dict(title=e["title"], institution=e.get("institution"), deadline=e["deadline"],
                      status=e.get("status"), eligibility=e["eligibility"]["status"],
                      missing=e["eligibility"]["missing"][:3], unknown=e["eligibility"]["unknown"][:3],
                      why=e["why"][:3], funding=(e.get("funding") or "")[:160])
                 for e in entries[:6]],
        next_steps=[dict(text=s["text"], detail=s.get("detail")) for s in steps],
    )
    text, mode = Bedrock().advise(json.dumps(context, ensure_ascii=False, default=str))
    return (text[:900] if text else None), mode


def answer(db, uid, question):
    ctx = build(db, uid, "mentor")
    p = ctx["student"]
    q = question.casefold()
    result = dict(mode="Local rules", links=[], proposal=None)
    entries = [f.snapshot for f in ctx["findings"]]
    entries.sort(key=lambda f: (-len(f["why"]), f["deadline"]))

    def reply(text, items=(), proposal=None, steps=None):
        links = [
            dict(title=f["title"], url=f["url"], checked=f["checked"])
            for f in items[:3]
        ]
        return {**result, "text": text, "links": links, "proposal": proposal, "steps": steps or []}

    def advice(intro):
        steps = plan(db, uid, ctx)
        text, mode = ai(question, p, entries, steps)
        if text:
            return {**reply(text, steps=steps), "mode": mode}
        return reply(intro, steps=steps)

    if score := re.search(r"ielts\s*[:=]?\s*(\d(?:[.,]\d+)?)", q):
        value = float(score[1].replace(",", "."))
        if value > 9:
            return reply("Check the IELTS score. The maximum is 9.")
        if re.search("what if|changes if|если|егер|suppose|would|\\?", q):
            hypothetical = p.model_copy(update={"ielts_score": value})
            changed = []
            for o in db.scalars(
                select(Opportunity).where(
                    Opportunity.import_key.is_not(None),
                    Opportunity.deadline >= now().date(),
                )
            ):
                a = snapshot(o.discovery["source"])
                if not approved(a) or a.ielts_minimum is None:
                    continue
                if (
                    eligibility(hypothetical, a)["missing"]
                    != eligibility(p, a)["missing"]
                ):
                    changed.append(
                        dict(
                            title=o.title,
                            url=str(a.source_url),
                            checked=a.last_checked_at,
                        )
                    )
            return reply(
                f"{len(changed)} confirmed IELTS checks would change. Other conditions still apply. "
                "I did not change your profile.",
                changed,
            )
        return reply(
            f"Save IELTS {value} and recheck your goals?",
            proposal={"ielts_score": value},
        )
    if re.search("stop|no longer|exclude|исключ|больше не", q):
        countries = interpret(question).criteria.preferred_countries
        if not countries and ctx["saved"] and "this country" in q:
            countries = [
                (max(ctx["saved"], key=lambda pair: pair[0].id)[1].discovery or {})
                .get("source", {})
                .get("country")
            ]
        if any(countries):
            return reply(
                "Exclude " + ", ".join(countries) + " from future suggestions?",
                proposal={
                    "excluded_countries": sorted(set(p.excluded_countries + countries))
                },
            )
        return reply("Which country should I exclude?")
    if "monitor" in q or "track " in q:
        return {
            **result,
            "text": "Review the new research goal before I start.",
            "mission": question,
        }
    if "similar" in q and ctx["saved"]:
        _, saved = max(ctx["saved"], key=lambda pair: pair[0].id)
        source = (saved.discovery or {}).get("source", {})
        similar = []
        for o in db.scalars(
            select(Opportunity).where(
                Opportunity.id != saved.id,
                Opportunity.deadline >= now().date(),
                Opportunity.import_key.is_not(None),
            )
        ):
            a = snapshot(o.discovery["source"])
            if (
                approved(a)
                and a.country == source.get("country")
                and a.opportunity_type == source.get("opportunity_type")
            ):
                similar.append(
                    dict(
                        title=o.title, url=str(a.source_url), checked=a.last_checked_at
                    )
                )
        return reply(
            "Same country and programme type as " + saved.title
            if similar
            else "No similar listings yet.",
            similar,
        )
    if re.search("why|missing|requirement|почему|не хватает", q):
        if not entries:
            return reply("Run a goal first so I can compare the requirements.")
        f = next(
            (
                x
                for x in entries
                if x["institution"].lower() in q or x["title"].lower() in q
            ),
            entries[0],
        )
        e = f["eligibility"]
        return reply(
            f["title"]
            + " · "
            + ", ".join(f["why"])
            + ". "
            + " ".join(
                e["excluded"] + e["missing"] + f["preferences"] + e["unknown"][:2]
            ),
            [f],
        )
    if "eligib" in q:
        matches = [
            x
            for x in entries
            if x["eligibility"]["status"] == "meets_known_requirements"
        ]
        return reply(
            "These meet known requirements."
            if matches
            else "No confirmed matches yet. Review the unresolved conditions in Atlas.",
            matches or entries,
        )
    if "graduate" in q or "master" in q:
        return reply(
            "Suggested preparation: compare entry requirements at "
            + (", ".join(p.institutions) or "your target universities")
            + ". List relevant projects and check which references each department accepts.",
            entries,
        )
    if re.search("what should|what do i|where do i|start|plan|help|advice|today|week|next|task|"
                 "что делать|с чего|помоги|сегодня|недел|не знаю|бүгін|не істеу", q):
        return advice("Here is what I would do next:")
    return advice("I did not catch that exactly, so here is what matters most right now:")
