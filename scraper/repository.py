"""Keep the last reliable source values separate from coordinator edits."""
from .normalizer import canonical, key
from .schemas import Award


def identity(a):
    cycle = a.cycle or (a.application_deadline.year if a.application_deadline else "?")
    return f"{a.source_name}:{a.source_id}:{cycle}"


def same_cycle(a, b):
    if a.cycle and b.cycle:
        return a.cycle == b.cycle
    if a.application_deadline and b.application_deadline:
        return a.application_deadline.year == b.application_deadline.year
    return True


def same_source(a, b):
    return (a.source_name == b.source_name and a.source_id == b.source_id or
            canonical(a.source_url) == canonical(b.source_url))


def match(a, candidates):
    possible = False
    direct = [old for old in candidates if same_cycle(a, old) and same_source(a, old)]
    if len(direct) > 1:
        return None, True
    if direct:
        return direct[0], False
    for old in candidates:
        if not same_cycle(a, old):
            continue
        title = key(a.title) == key(old.title)
        org = a.organization and key(a.organization) == key(old.organization)
        link = (a.official_application_url and old.official_application_url and
                canonical(a.official_application_url) == canonical(old.official_application_url))
        if title and (link or org and a.application_deadline and
                      a.application_deadline == old.application_deadline):
            return old, False
        possible = possible or title or bool(link and org)
    return None, possible


GROUPS = {
    "deadline": "application_deadline",
    "documents": "documents",
    "funding": "funding_type tuition_covered accommodation_covered travel_covered monthly_stipend insurance_covered application_fee funding use",
    "eligibility": "eligible_nationalities excluded_nationalities degree_levels fields_of_study minimum_gpa gpa_scale minimum_age maximum_age language_requirements ielts_minimum toefl_minimum eligible_study_years eligibility",
    "availability": "availability",
}


def snapshot(data):
    return Award.model_validate(data)


def reconcile(old, incoming):
    before = old.model_dump(mode="json")
    new = incoming.model_dump(mode="json")
    new["created_at"] = before["created_at"]
    new["updated_at"] = before["updated_at"]
    for field, value in before.items():
        if new[field] is None or new[field] == "unknown":
            new[field] = value
    evidence = {**before["evidence"], **new["evidence"]}
    # A partial document list cannot prove that a requirement was removed.
    if old.documents and incoming.documents is not None:
        by_name = {d["document_name"]: d for d in before["documents"]}
        for doc in new["documents"]:
            name = doc["document_name"]
            previous = by_name.get(name, {})
            by_name[name] = {**previous, **{k: v for k, v in doc.items() if v is not None}}
        new["documents"] = list(by_name.values())
    if old.application_deadline and not incoming.application_deadline:
        new["deadline_kind"] = "fixed"
        if "closing" in before["evidence"]:
            evidence["closing"] = before["evidence"]["closing"]
    new["evidence"] = evidence
    merged = snapshot(new)
    changes = []
    if merged.content_hash == old.content_hash:
        return merged, changes
    merged.updated_at = incoming.last_checked_at
    for kind, fields in GROUPS.items():
        for field in fields.split():
            previous = before.get(field, before["evidence"].get(field))
            current = new.get(field, evidence.get(field))
            if previous is not None and current is not None and previous != current:
                changes.append(dict(change_type=kind + "_changed", field=field,
                                    old_value=previous, new_value=current,
                                    at=new["last_checked_at"]))
    return merged, changes


def visible(a):
    return dict(title=a.title, description=(a.description or str(a.source_url))[:1500],
                deadline=a.application_deadline)


def persist(awards, owner_id, stats):
    from sqlalchemy import select
    from sqlalchemy.orm import Session
    from db.models import engine, User, Opportunity, Item

    with Session(engine) as db, db.begin():
        owner = db.get(User, owner_id)
        if not owner or owner.role != "coordinator":
            raise ValueError("SCRAPER_OWNER_ID must identify a coordinator")
        rows = db.scalars(select(Opportunity).where(Opportunity.import_key.is_not(None))
                          .with_for_update()).all()
        manual = {(key(t), d) for t, d in db.execute(select(Opportunity.title, Opportunity.deadline)
                  .where(Opportunity.import_key.is_(None)))}
        known = {r.import_key: snapshot(r.discovery["source"]) for r in rows}
        records = {r.import_key: r for r in rows}
        for a in awards:
            old, possible = match(a, known.values())
            if (key(a.title), a.application_deadline) in manual or possible:
                stats["review_skipped"] += 1
                continue
            if old:
                stored_key = next(k for k, value in known.items() if value is old)
                row = records[stored_key]
                if row.discovery.get("archived") or not same_source(old, a):
                    stats["duplicates_skipped"] += 1
                    continue
                merged, changes = reconcile(old, a)
                overrides = set(row.discovery.get("overrides", []))
                for field, previous in visible(old).items():
                    if getattr(row, field) != previous:
                        overrides.add(field)
                    if field not in overrides:
                        setattr(row, field, visible(merged)[field])
                row.discovery = dict(source=merged.model_dump(mode="json"),
                                     changes=row.discovery["changes"] + changes,
                                     overrides=sorted(overrides))
                stats["deadline_changes"] += sum(c["change_type"] == "deadline_changed" for c in changes)
                stats["updated" if merged.content_hash != old.content_hash else "unchanged"] += 1
                known[row.import_key] = merged
                continue
            if not a.application_deadline or len(a.title) > 120:
                stats["review_skipped"] += 1
                continue
            row = Opportunity(owner=owner_id, **visible(a), import_key=identity(a),
                              discovery=dict(source=a.model_dump(mode="json"), changes=[]))
            db.add(row)
            db.flush()
            labels = set()
            for doc in a.documents or []:
                label = doc.document_name
                if doc.is_required is not None and len(label) <= 100 and key(label) not in labels:
                    labels.add(key(label))
                    db.add(Item(opportunity=row.id, label=label, mandatory=doc.is_required))
            known[row.import_key] = a
            records[row.import_key] = row
            stats["new"] += 1
