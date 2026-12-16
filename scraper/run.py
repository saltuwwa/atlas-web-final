"""Standalone collector. Database writes require --database."""
import argparse
from collections import Counter
from contextlib import contextmanager
import json
import os
from pathlib import Path
import sys
import time

import httpx
from dotenv import load_dotenv

from .fetcher import Fetcher
from .repository import match, persist
from .sources import auckland, sydney

SOURCES = {s.NAME: s for s in (sydney, auckland)}


def log(**data):
    print(json.dumps(data), file=sys.stderr)


@contextmanager
def lock():
    folder = Path(__file__).resolve().parents[1] / ".folio"
    folder.mkdir(exist_ok=True)
    with (folder / "scraper.lock").open("a+b") as handle:
        handle.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def collect(client, sources, stats, limit=None, pages=3, max_details=None, offset=0):
    awards = []
    for source in sources:
        start_count = len(awards)
        stats["sources_checked"] += 1
        url = source.START
        visited = set()
        cache = {}
        try:
            fetch = Fetcher(client, url, stats)
            for _ in range(pages):
                if not url or url in visited:
                    break
                visited.add(url)
                rows, url = source.listing(fetch.page(url), url)
                if not rows:
                    raise ValueError("empty listing")
                start = offset % len(rows)
                for row in rows[start:]+rows[:start]:
                    if limit and len(awards) >= limit:
                        return awards
                    try:
                        if row.source_id not in cache:
                            if max_details is not None and stats["details"] >= max_details:
                                return awards
                            stats["details"] += 1
                            cache.clear()
                            cache[row.source_id] = fetch.page(row.source_url)
                        award = source.detail(cache[row.source_id], row)
                        old, possible = match(award, awards)
                        if old:
                            stats["duplicates_skipped"] += 1
                            continue
                        if possible:
                            stats["possible_duplicates"] += 1
                        awards.append(award)
                    except Exception as exc:
                        stats["failed_requests" if isinstance(exc, httpx.HTTPError) else "rejected"] += 1
                        log(source=source.NAME, path=row.source_id, error=type(exc).__name__)
                        if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code in (403, 429):
                            url = None
                            break
                        if isinstance(exc, RuntimeError):
                            url = None
                            break
                if limit and len(awards) >= limit:
                    return awards
        except Exception as exc:
            stats["failed_requests" if isinstance(exc, httpx.HTTPError) else "rejected"] += 1
            log(source=source.NAME, error=type(exc).__name__)
        if len(awards) == start_count:
            log(source=source.NAME, event="no_valid_details")
            stats["empty_sources"] += 1
    return awards


def export(path, awards):
    output = Path(path)
    temp = output.with_suffix(output.suffix + ".tmp")
    temp.write_text(json.dumps([a.model_dump(mode="json") for a in awards],
                               indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temp.replace(output)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", choices=SOURCES)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--database", action="store_true")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--export", type=Path)
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("limit must be positive")
    load_dotenv()
    started = time.monotonic()
    stats = Counter(dict.fromkeys(("sources_checked pages_visited new updated unchanged "
                        "deadline_changes duplicates_skipped failed_requests rejected "
                        "review_skipped collected").split(), 0))
    try:
        with lock(), httpx.Client(timeout=httpx.Timeout(15, connect=6)) as client:
            sources = [SOURCES[args.source]] if args.source else SOURCES.values()
            awards = collect(client, sources, stats, args.limit)
            stats["collected"] = len(awards)
            if not awards:
                return 1
            if args.export or not (args.database or args.dry_run):
                path = args.export or Path(".folio/opportunities.json")
                if (stats["failed_requests"] or stats["empty_sources"]) and path.exists():
                    path = path.with_suffix(".partial.json")
                export(path, awards)
            if args.database and not args.dry_run:
                changes = Counter()
                persist(awards, int(os.environ["SCRAPER_OWNER_ID"]), changes)
                stats.update(changes)
            return int(bool(stats["failed_requests"] or stats["empty_sources"]))
    except Exception as exc:
        log(event="run_failed", error=type(exc).__name__)
        return 1
    finally:
        log(event="summary", **stats, seconds=round(time.monotonic() - started, 2))


if __name__ == "__main__":
    sys.exit(main())
