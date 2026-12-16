from datetime import date
import os
from uuid import uuid4

from sqlalchemy import event
from sqlalchemy.orm import Session


def test_planner_query_budget(monkeypatch):
    from sqlalchemy.engine import make_url
    url = os.environ['TEST_DATABASE_URL']
    assert make_url(url).database == 'folio_test'
    from alembic import command
    from alembic.config import Config
    monkeypatch.setenv('DATABASE_URL', url)
    from api.planner import planner
    from db.models import engine, Application, Completed, Item, Opportunity, User
    assert engine.url.database == 'folio_test'
    command.upgrade(Config('db/alembic.ini'), 'head')
    with Session(engine) as db:
        students = [User(username=uuid4().hex, digest='unused') for _ in range(2)]
        db.add_all(students)
        db.flush()
        programs = [Opportunity(owner=students[0].id, title=str(i), description='',
                                deadline=date(2030, 1, 1)) for i in range(221)]
        db.add_all(programs)
        db.flush()
        docs = [Item(opportunity=o.id, label=label, mandatory=label!='Letter')
                for o in programs for label in ('CV','Essay','Letter')]
        apps = [Application(student=u.id, opportunity=programs[0].id) for u in students]
        db.add_all(docs + apps)
        db.flush()
        db.add_all([Completed(application=apps[0].id, item=d.id) for d in docs[:2]])
        db.flush()
        counts = []
        @event.listens_for(engine, 'before_cursor_execute')
        def count(*args):
            counts.append(1)
        for i, student in enumerate(students):
            counts.clear()
            rows = planner(student, db)['listings']
            assert len(rows) >= 221
            row = next(r for r in rows if r['id'] == programs[0].id)
            assert row['application'] == apps[i].id
            assert row['ready'] == (i == 0)
            assert [d['done'] for d in row['documents']] == [i == 0, i == 0, False]
            assert len(counts) <= 3
        event.remove(engine, "before_cursor_execute", count)
