"""python -m scout.run --all  (daily) or --mission ID (manual)."""

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import time
from types import SimpleNamespace

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import engine
from scraper.fetcher import Fetcher
from scraper.repository import persist, snapshot
from scraper.run import SOURCES, collect, lock
from .db import Mission, Run
from .domain import now
from .context import profile
from .engine import claim, execute, fail, finish, maximum, record
from .provider import Bedrock
from .sources import PAGES, extract, approved


def bundled():
    root = Path(__file__).resolve().parent.parent
    return [
        snapshot(a)
        for path in ("scout/programs.json", "scraper/opportunities.json")
        for a in json.loads((root / path).read_text("utf8"))
    ]


def refresh(seed=False, scheduled=False):
    with Session(engine) as db, db.begin():
        if scheduled and db.scalar(
            select(Run).where(
                Run.mission.is_(None),
                Run.started >= now().replace(hour=0, minute=0, second=0, microsecond=0),
                Run.brief["seed"].as_boolean().is_(False),
                Run.status.in_(["completed", "partial"]),
            )
        ):
            return True
        rid = claim(db)
        if not rid:
            return False
    stats, review = Counter(), {}
    try:
        owner = int(os.environ["SCRAPER_OWNER_ID"])
        end = time.monotonic() + maximum()
        awards = []
        if seed:
            awards = bundled()
        else:
            with lock(), httpx.Client(timeout=10) as client:
                client.scout_end = end
                client.scout_attempts = min(
                    4, max(1, int(os.getenv("SCOUT_ATTEMPTS", "3")))
                )
                remaining = int(os.getenv("SCOUT_MAX_DETAILS", "20"))
                for name, (url, *_) in PAGES.items():
                    if remaining <= 0 or time.monotonic() >= end:
                        break
                    remaining -= 1
                    try:
                        page = Fetcher(client, url, stats).page(url)
                        content = " ".join(page.stripped_strings)
                        awards.append(extract(name, content))
                        if "eligibility" not in awards[-1].evidence:
                            candidates, mode = Bedrock().extract_requirements(
                                content[:2000]
                            )
                            review[name] = dict(
                                url=url,
                                mode=mode,
                                candidates=candidates,
                                status="needs_review",
                            )
                    except (ValueError, RuntimeError, httpx.HTTPError):
                        stats["failed_requests"] += 1
                for i, source in enumerate(SOURCES.values()):
                    if remaining <= 0 or time.monotonic() >= end:
                        break
                    count = max(1, remaining // (len(SOURCES) - i))
                    day = now().date().toordinal()
                    if source.NAME == "sydney":
                        faculty = [
                            "general",
                            "faculty/engineering",
                            "faculty/science",
                            "faculty/business",
                            "faculty/arts-social-sciences",
                            "faculty/architecture",
                        ][day % 6]
                        source = SimpleNamespace(
                            NAME=source.NAME,
                            listing=source.listing,
                            detail=source.detail,
                            START=source.START.replace(
                                "general.html", faculty + ".html"
                            ),
                        )
                    batch = Counter()
                    awards.extend(
                        collect(
                            client,
                            [source],
                            batch,
                            max_details=count,
                            offset=day * count,
                        )
                    )
                    remaining -= batch["details"]
                    stats.update(batch)
                if time.monotonic() >= end:
                    stats["timeout"] += 1
        if not all(approved(a) for a in awards):
            raise ValueError("Rejected source")
        with Session(engine) as db:
            if not record(db, rid, f"Validated {len(awards)} public records"):
                return False
        persist(awards, owner, stats)
        with Session(engine) as db, db.begin():
            job = db.get(Run, rid, with_for_update=True)
            job.brief = dict(stats=dict(stats), review=review, seed=seed)
            partial = any(
                stats[k]
                for k in ("failed_requests", "timeout", "rejected", "empty_sources")
            )
            finish(
                job,
                ("partial" if partial else "completed") if awards else "failed",
                f"Imported {stats['new']} records",
            )
        print(dict(stats))
        return bool(awards)
    except Exception as exc:
        fail(rid, exc)
        print("Catalogue unavailable:", type(exc).__name__)
        return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--mission", type=int)
    parser.add_argument("--user", type=int)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--refresh-catalogue", action="store_true")
    parser.add_argument("--seed", action="store_true")
    parser.add_argument("--no-llm", action="store_true")
    args = parser.parse_args()
    if args.no_llm:
        os.environ["SCOUT_LLM_ENABLED"] = "false"
    query = select(Mission.id).where(Mission.active)
    if args.user is not None:
        query = query.where(Mission.student == args.user)
    elif args.mission is not None:
        query = query.where(Mission.id == args.mission)
    else:
        query = query.where(Mission.next_at <= now())
    if args.dry_run:
        with Session(engine) as db:
            print(
                "Due missions:",
                len(db.scalars(query).all()),
                "Bundled records:",
                len(bundled()),
            )
        return 0
    ok = True
    if args.seed or args.refresh_catalogue or (args.all and now().hour >= 8):
        ok = refresh(args.seed, args.all and not args.seed)
    if args.all or args.mission is not None or args.user is not None:
        with Session(engine) as db:
            ids = db.scalars(query).all()
        if args.mission is not None and not ids:
            print("Mission missing or paused")
            return 1
        for mid in ids:
            with Session(engine) as db, db.begin():
                m = db.scalar(
                    select(Mission)
                    .where(Mission.id == mid, Mission.id.in_(query))
                    .with_for_update()
                )
                if (
                    m
                    and args.all
                    and profile(db, m.student).get("profile", {}).get("frequency")
                    == "manual"
                ):
                    continue
                rid = claim(db, m) if m else None
            if rid:
                execute(rid)
                with Session(engine) as db:
                    job = db.get(Run, rid)
                    print(mid, job.status)
                    ok &= job.status in ("completed", "partial")
            else:
                ok = False
    return int(not ok)


if __name__ == "__main__":
    raise SystemExit(main())
