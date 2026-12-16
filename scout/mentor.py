"""Read-only, evidence-linked replies. The browser confirms writes via normal APIs."""

import re

from sqlalchemy import select
from db.models import Opportunity
from scraper.repository import snapshot
from .context import build
from .engine import roadmap
from .domain import eligibility, interpret, now
from .sources import approved


def answer(db, uid, question):
    ctx = build(db, uid, "mentor")
    p = ctx["student"]
    q = question.casefold()
    result = dict(mode="Local rules", links=[], proposal=None)
    entries = [f.snapshot for f in ctx["findings"]]
    entries.sort(key=lambda f: (-len(f["why"]), f["deadline"]))

    def reply(text, items=(), proposal=None):
        links = [
            dict(title=f["title"], url=f["url"], checked=f["checked"])
            for f in items[:3]
        ]
        return {**result, "text": text, "links": links, "proposal": proposal}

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
    if re.search("today|week|next|task|сегодня|недел|бүгін", q):
        tasks = [t for t in roadmap(db, uid, ctx) if not t["done"]]
        return reply(
            " · ".join(t["label"] + " by " + t["deadline"] for t in tasks[:3])
            or "No outstanding document tasks. Review your latest findings.",
            entries,
        )
    return reply(
        "I can check this week’s tasks, explain a match, compare an IELTS score or monitor a university."
    )
