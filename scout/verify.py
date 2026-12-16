"""Live check: re-read the official page and compare it with what Atlas stored.

Only approved official URLs are fetched (no user-supplied URLs), robots.txt is
respected through the shared Fetcher, and page text is treated as data only.
"""

import re
from collections import Counter

import httpx
from sqlalchemy import select

from scraper.fetcher import Fetcher
from scraper.repository import snapshot
from .db import Finding
from .domain import now
from .sources import approved

CLOSED = re.compile(
    r"applications? (?:are |is )?(?:now )?closed|(?:call|portal|application window) (?:is )?(?:now )?closed"
    r"|no longer accepting applications",
    re.I,
)
SHOUTED = re.compile(r"\bCLOSED\b")
OPEN = re.compile(
    r"applications? (?:are |is )?(?:now )?open|call (?:is )?(?:now )?open|apply now", re.I
)


def norm(text):
    return " ".join(text.split()).casefold()


def read(url):
    with httpx.Client(timeout=10) as client:
        client.scout_attempts = 1
        page = Fetcher(client, url, Counter()).page(url)
        return " ".join(page.stripped_strings)


def check(db, o, fetch=read):
    source = (o.discovery or {}).get("source")
    if not source:
        raise ValueError("No official source")
    a = snapshot(source)
    if not approved(a):
        raise ValueError("Unapproved provider")
    url = str(a.source_url)
    try:
        text = " ".join(fetch(url).split())
    except (ValueError, RuntimeError, httpx.HTTPError):
        return dict(url=url, checked=now().isoformat(), reachable=False, quotes=[], closed=False, open=False)
    page = norm(text)
    quotes = [
        dict(label=key, text=value, found=norm(value) in page)
        for key, value in a.evidence.items()
        if value
    ]
    closed = bool(CLOSED.search(text) or SHOUTED.search(text))
    result = dict(
        url=url,
        checked=now().isoformat(),
        reachable=True,
        quotes=quotes,
        closed=closed,
        open=bool(OPEN.search(text)) and not closed,
    )
    if closed and source.get("availability") != "closed":
        source = {**source, "availability": "closed", "opportunity_status": "closed"}
        for f in db.scalars(select(Finding).filter_by(opportunity=o.id)):
            f.snapshot = {**f.snapshot, "status": "closed"}
    o.discovery = {**o.discovery, "source": source, "live": result}
    return result
