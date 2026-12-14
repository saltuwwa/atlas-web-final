from ..normalizer import build, clean, discover
from ..documents import documents

NAME = "auckland"
START = "https://www.auckland.ac.nz/en/study/scholarships-and-awards/find-a-scholarship.html"


def listing(soup, base):
    rows, more = discover(soup, base, NAME, 'a[href*="/find-a-scholarship/"]',
                          "/en/study/scholarships-and-awards/find-a-scholarship/")
    rows = [r for r in rows if any(w in r.title.lower() for w in
            ("scholarship", "exchange award", "fellowship", "research internship", "summer school"))]
    rows.sort(key=lambda r: "international" not in r.title.lower())
    return rows, more


def detail(soup, row):
    def value(field):
        return clean(soup.select_one(f"[data-scholarship-{field}]"))

    title = soup.select_one("h1[data-page-title]")
    if not title or not soup.select_one("[data-scholarship-application-status]"):
        raise ValueError("missing Auckland fields")
    raw = dict(opening=value("opening-date"), closing=value("closing-date"),
               eligibility=value("applicable-study"), funding=value("value"),
               use=value("use"), status=value("application-status"))
    status = {"not currently open for applications": "closed",
              "currently open for applications": "open",
              "open for applications": "open"}.get(raw["status"].lower())
    return build(row, clean(title), "University of Auckland", "New Zealand", raw,
                 duration=value("tenure") or None, availability=status,
                 description=raw["eligibility"] or None, documents=documents(soup))
