from ..normalizer import build, canonical, clean, discover
from ..documents import documents

NAME = "sydney"
START = "https://www.sydney.edu.au/scholarships/international/bachelors-honours/general.html"


def listing(soup, base):
    return discover(soup, base, NAME, "tr td a[href]", "/scholarships/")


def detail(soup, row):
    title = clean(soup.h1 or soup.h2)
    table = soup.select_one("table")
    if table:
        headers = [clean(h).lower().removeprefix("key ") for h in table.select("th")]
        if headers != ["value", "eligibility", "open date", "close date"]:
            raise ValueError("unknown table")
        funding, eligibility, opening, closing = map(clean, table.select("td"))
    elif soup.select_one("div.cmp-text h3"):
        lines = [clean(p) for p in soup.select("div.cmp-text p")]
        opening = next((t[13:] for t in lines if t.startswith("Opening date ")), "")
        closing = next((t[13:] for t in lines if t.startswith("Closing date ")), "")
        funding = next((t for t in lines if t.startswith("$")), "")
        heading = next(h for h in soup.select("div.cmp-text h3") if clean(h) == "Eligibility")
        eligibility = clean(heading.parent).removeprefix("Eligibility ")
    else:
        raise ValueError("missing Sydney highlights")
    raw = dict(funding=funding, eligibility=eligibility, opening=opening, closing=closing)
    apply = next((a for a in soup.select("a[href]") if clean(a).lower() == "apply now"), None)
    return build(row, title, "University of Sydney", "Australia", raw,
                 description=eligibility or None, documents=documents(soup),
                 availability="open" if opening.lower() == "currently open" and
                 "now closed" not in clean(soup).lower() else None,
                 tuition_covered=True if funding.lower().startswith("100% tuition fees") else None,
                 official_application_url=canonical(apply["href"], str(row.source_url)) if apply else None)
