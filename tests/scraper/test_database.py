from collections import Counter
from datetime import date
import os
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from scraper.repository import persist
from scraper.schemas import Award, Document


def test_import_and_progress(monkeypatch):
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("requires dedicated folio_test PostgreSQL")
    target = make_url(url)
    assert target.get_backend_name() == "postgresql" and target.database == "folio_test"
    monkeypatch.setenv("DATABASE_URL", url)
    from db.models import engine, Opportunity, User, Item, Completed, Application
    assert engine.url == target
    command.upgrade(Config("db/alembic.ini"), "head")
    with Session(engine) as db, db.begin():
        owner = User(username=uuid4().hex, digest="test", role="coordinator")
        student = User(username=uuid4().hex, digest="test", role="student")
        db.add_all([owner, student])
        db.flush()
        oid, sid = owner.id, student.id
    uid = uuid4().hex
    a = Award(title=uid, source_name="fixture", source_url=f"https://example.org/{uid}",
              source_id=uid, opportunity_type="scholarship", application_deadline="2030-03-05",
              documents=[Document(document_name="CV", is_required=True,
                                  original_source_text="CV is required")])
    stats = Counter()
    persist([a], oid, stats)
    persist([a], oid, stats)
    assert stats["new"] == stats["unchanged"] == 1
    with Session(engine) as db, db.begin():
        row = db.scalars(select(Opportunity).filter_by(title=uid)).one()
        row.title = "Coordinator correction"
        rid = row.id
        item = db.scalars(select(Item).filter_by(opportunity=rid)).one()
        app = Application(student=sid, opportunity=rid)
        db.add(app)
        db.flush()
        progress = app.id, item.id
        db.add(Completed(application=app.id, item=item.id))
    b = a.model_copy(update={"title": uid+" changed", "application_deadline": date(2030, 3, 2),
                             "documents": None})
    persist([b], oid, stats)
    persist([b], oid, stats)
    assert stats["deadline_changes"] == 1
    with Session(engine) as db, db.begin():
        row = db.get(Opportunity, rid)
        assert row.title == "Coordinator correction" and row.deadline == date(2030, 3, 2)
        assert row.discovery["changes"][0]["old_value"] == "2030-03-05"
        assert row.discovery["source"]["documents"][0]["document_name"] == "CV"
        assert db.get(Completed, progress)
        row.discovery = {**row.discovery, "archived": True}
    persist([a], oid, stats)
    assert stats["duplicates_skipped"] == 1
    with pytest.raises(ValueError):
        persist([a], sid, stats)
