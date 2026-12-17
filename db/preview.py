"""Optional local preview with SQLite when PostgreSQL is unavailable."""
import os
from pathlib import Path
from secrets import token_hex
os.chdir(Path(__file__).resolve().parent.parent)
os.environ["DATABASE_URL"]="sqlite:///preview.db"
os.environ["JWT_SECRET"]=token_hex(32)
from db.models import Base,engine
import scout.db
from sqlalchemy import event
@event.listens_for(engine,"connect")
def foreign_keys(connection, record):
    connection.execute("PRAGMA foreign_keys=ON")
def prepare_preview():
    from sqlalchemy import inspect
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        if "started" not in {c["name"] for c in inspect(conn).get_columns("applications")}:
            conn.exec_driver_sql("ALTER TABLE applications ADD COLUMN started BOOLEAN NOT NULL DEFAULT 0")
        if "withdrawn_at" not in {c["name"] for c in inspect(conn).get_columns("applications")}:
            conn.exec_driver_sql("ALTER TABLE applications ADD COLUMN withdrawn_at DATETIME")
        columns = {c["name"] for c in inspect(conn).get_columns("opportunities")}
        if "import_key" not in columns:
            conn.exec_driver_sql("ALTER TABLE opportunities ADD COLUMN import_key VARCHAR")
            conn.exec_driver_sql("CREATE UNIQUE INDEX uq_import_key ON opportunities(import_key)")
        if "discovery" not in columns:
            conn.exec_driver_sql("ALTER TABLE opportunities ADD COLUMN discovery JSON")
        columns = {c["name"] for c in inspect(conn).get_columns("users")}
        if "email" not in columns:
            conn.exec_driver_sql("ALTER TABLE users ADD COLUMN email VARCHAR")
        if "name" not in columns:
            conn.exec_driver_sql("ALTER TABLE users ADD COLUMN name VARCHAR")
        if "token_version" not in columns:
            conn.exec_driver_sql("ALTER TABLE users ADD COLUMN token_version INTEGER NOT NULL DEFAULT 0")
        if "google_sub" not in columns:
            conn.exec_driver_sql("ALTER TABLE users ADD COLUMN google_sub VARCHAR")
            conn.exec_driver_sql("CREATE UNIQUE INDEX uq_users_google_sub ON users(google_sub)")


def load_snapshot(filename=None):
    import json
    from collections import Counter
    from sqlalchemy import select
    from db.models import Session, User, Opportunity
    from scraper.repository import persist, snapshot

    with Session(engine) as db:
        if not filename and db.scalar(select(Opportunity.id).where(Opportunity.import_key.is_not(None))):
            return
        owner = db.scalar(select(User.id).filter_by(role="coordinator").order_by(User.id))
    path = Path(filename or "scraper/opportunities.json")
    awards = [snapshot(item) for item in json.loads(path.read_text(encoding="utf-8"))]
    stats = Counter()
    persist(awards, owner, stats)
    print("Scholarship import", dict(stats))


prepare_preview()
if __name__=="__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--import-file")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    import db.seed
    load_snapshot(args.import_file)
    import uvicorn
    uvicorn.run("main:app",host="127.0.0.1",port=args.port)
