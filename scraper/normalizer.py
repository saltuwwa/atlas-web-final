from datetime import datetime
import re
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit
from pydantic import HttpUrl

from .schemas import Award, Listing


def canonical(url, base=""):
    parsed = urlsplit(str(HttpUrl(urljoin(base, str(url)))))
    if parsed.scheme != "https" or parsed.username or parsed.password or parsed.port:
        raise ValueError("HTTPS without credentials or custom port required")
    query = sorted((k, v) for k, v in parse_qsl(parsed.query)
                   if not k.lower().startswith("utm_") and k not in {"fbclid", "gclid"})
    return urlunsplit(("https", parsed.netloc, parsed.path, urlencode(query), ""))


def key(text):
    return re.sub(r"[\W_]+", "", (text or "").casefold())


def clean(node):
    return " ".join(node.get_text(" ", strip=True).split()) if node else ""


def day(text):
    value = re.sub(r"^(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),? ", "", text or "")
    for pattern in ("%Y-%m-%d", "%d %B %Y", "%d %b %Y", "%B %d, %Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(value, pattern).date()
        except ValueError:
            continue
    return None


def discover(html, base, name, selector, path):
    rows = []
    for link in html.select(selector):
        try:
            url = canonical(link["href"], base)
        except ValueError:
            continue
        parts = urlsplit(url)
        if parts.hostname == urlsplit(base).hostname and parts.path.startswith(path) and clean(link):
            rows.append(Listing(title=clean(link), source_name=name,
                                source_url=url, source_id=parts.path))
    more = html.select_one('a[rel~="next"][href]')
    return rows, canonical(more["href"], base) if more else None


def build(row, title, university, country, raw, **fields):
    if key(row.title).removeprefix("the") != key(title).removeprefix("the"):
        raise ValueError("listing/detail mismatch")
    evidence = {k: v for k, v in raw.items() if v}
    closing = raw.get("closing", "")
    kind = "rolling" if closing.lower() in {"rolling", "rolling deadline"} else "unknown"
    types = {"summer school": "summer_school", "research internship": "research_internship",
             "research program": "research_program", "exchange program": "exchange_program",
             "fellowship": "fellowship", "scholarship": "scholarship"}
    category = next((v for k, v in types.items() if k in title.lower()), "scholarship")
    years = re.findall(r"\b20\d{2}(?:/\d{2,4})?\b", title)
    eligibility = raw.get("eligibility", "").casefold()
    levels = {"masters degree": "master", "doctoral degree": "phd",
              "undergraduate degree": "bachelor"}
    if not re.search(r"\b(or|and|postgraduate|except|not)\b", eligibility):
        for phrase, level in levels.items():
            if phrase in eligibility:
                fields["degree_levels"] = [level]
    if eligibility.startswith("indian citizen and resident "):
        fields["eligible_nationalities"] = ["India"]
    return Award(**row.model_dump(exclude={"title"}), title=title, university=university,
                 organization=university, country=country, evidence=evidence,
                 opportunity_type=category, cycle=years[0] if len(years) == 1 else None,
                 application_deadline=day(closing), deadline_kind=kind,
                 application_open_date=day(raw.get("opening")), **fields)
