from collections import Counter
from datetime import date
from pathlib import Path

import httpx
import pytest
from bs4 import BeautifulSoup

from scraper.documents import documents
from scraper.fetcher import Fetcher
from scraper.normalizer import canonical, day
from scraper.repository import match, reconcile
from scraper.run import collect, lock
from scraper.sources import auckland, sydney


def html(source, kind):
    path = Path(__file__).parent / "fixtures" / f"{source.NAME}_{kind}.html"
    return path.read_text(encoding="utf8")


def parsed(source):
    listing = BeautifulSoup(html(source, "listing"), "html.parser")
    rows, more = source.listing(listing, source.START)
    assert not more and len(rows) == 1
    return source.detail(BeautifulSoup(html(source, "detail"), "html.parser"), rows[0])


def test_real_pages():
    a = parsed(auckland)
    assert a.application_deadline == date(2026, 10, 21)
    assert a.duration == "One year" and a.minimum_gpa is None
    b = parsed(sydney)
    assert b.tuition_covered and b.official_application_url.host == "sydney.au1.qualtrics.com"
    assert b.deadline_kind == "unknown" and b.documents is None


@pytest.mark.parametrize("value", ["2027-02-05", "5 February 2027", "February 5, 2027", "05/02/2027"])
def test_date(value):
    assert day(value) == date(2027, 2, 5)


def test_invalid():
    for value in ("31 February 2027", "5 May", "TBC", "4 April 2027 or 3 May 2027"):
        assert day(value) is None
    with pytest.raises(ValueError):
        canonical("javascript:alert(1)")


def test_documents():
    d = documents(BeautifulSoup("""<ul><li>You must submit two recommendation letters</li>
                  <li>Optional: CV</li><li>Documents: Portfolio</li>
                  <li>Does not resume study</li></ul>""", "html.parser"))
    assert [x.is_required for x in d] == [True, False, None]
    assert d[0].quantity == 2 and "two" in d[0].original_source_text


def test_duplicates():
    a = parsed(sydney)
    other = a.model_copy(update=dict(source_name="second", source_id="unique",
                        source_url="https://example.org/a", title=a.title.upper(),
                        official_application_url=str(a.official_application_url)+"?utm_source=x"))
    assert match(other, [a]) == (a, False)
    other.official_application_url = None
    assert match(other, [a]) == (None, True)
    a.cycle, other.cycle = "2025", "2026"
    assert match(other, [a]) == (None, False)


def test_changes():
    a = parsed(auckland)
    new = a.model_copy(update=dict(application_deadline=date(2026, 10, 15),
                                  evidence={"funding": "updated"}, availability="open"))
    merged, changes = reconcile(a, new)
    assert {c["change_type"] for c in changes} == {"deadline_changed", "funding_changed", "availability_changed"}
    assert changes[0]["new_value"] == "2026-10-15"
    missing = new.model_copy(update=dict(application_deadline=None, evidence={},
                                        deadline_kind="unknown", availability=None))
    final, changes = reconcile(merged, missing)
    assert not changes and final.application_deadline == date(2026, 10, 15)
    assert final.evidence["funding"] == "updated"


def test_expired_and_rolling():
    a = parsed(sydney)
    data = a.model_dump()
    data["application_deadline"] = "2000-01-01"
    assert type(a).model_validate(data).opportunity_status == "expired"
    data.update(application_deadline=None, deadline_kind="rolling")
    assert type(a).model_validate(data).deadline_kind == "rolling"


def test_temporary_failure_and_robots(monkeypatch):
    monkeypatch.setattr("scraper.fetcher.time.sleep", lambda delay: None)
    attempts = Counter()

    def reply(req):
        attempts[req.url.host] += 1
        if "sydney" in req.url.host:
            return httpx.Response(503)
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /private")
        if attempts[req.url.host] == 2:
            return httpx.Response(429, headers={"Retry-After": "3"})
        kind = "listing" if str(req.url) == auckland.START else "detail"
        return httpx.Response(200, headers={"content-type": "text/html"}, text=html(auckland, kind))

    with httpx.Client(transport=httpx.MockTransport(reply)) as client:
        stats = Counter()
        assert len(collect(client, [sydney, auckland], stats)) == 1
        assert stats["failed_requests"] == 1
        assert attempts["www.sydney.edu.au"] == 3
        fetch = Fetcher(client, auckland.START, stats)
        for url in ("https://example.org", "https://www.auckland.ac.nz/private"):
            with pytest.raises(ValueError):
                fetch.page(url)


def test_overlap():
    with lock(), pytest.raises(OSError), lock():
        pass


def test_dry_run(monkeypatch, tmp_path):
    from scraper import run
    path = tmp_path / "result.json"
    monkeypatch.setattr("sys.argv", ["run", "--database", "--dry-run", "--export", str(path)])
    monkeypatch.setattr(run, "collect", lambda *args: [parsed(sydney)])
    monkeypatch.setattr(run, "persist", lambda *args: pytest.fail("database touched"))
    assert run.main() == 0 and path.exists()


def test_partial_documents_and_new_cycle():
    a = parsed(sydney)
    a.documents = documents(BeautifulSoup("<p>Required documents: CV</p><p>Passport is required</p>", "html.parser"))
    b = a.model_copy(update={"documents": documents(BeautifulSoup("<p>Optional: CV</p>", "html.parser"))})
    merged, changes = reconcile(a, b)
    assert len(merged.documents) == 2 and changes[0]["change_type"] == "documents_changed"
    assert match(a.model_copy(update={"application_deadline": date(2027, 1, 1)}),
                 [a.model_copy(update={"application_deadline": date(2026, 1, 1)})]) == (None, False)


def test_snapshot():
    import json
    from scraper.schemas import Award
    data = json.loads(Path("scraper/opportunities.json").read_text(encoding="utf8"))
    assert len({a["source_url"] for a in data}) == len(data) >= 30
    for row in data:
        assert Award.model_validate(row).content_hash == row["content_hash"]
