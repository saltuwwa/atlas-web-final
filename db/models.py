import os
from urllib.parse import parse_qsl, urlencode, urlsplit
from dotenv import load_dotenv
from sqlalchemy import Column, Integer, String, Date, DateTime, ForeignKey, UniqueConstraint, Boolean, create_engine
from sqlalchemy.orm import DeclarativeBase, Session
from sqlalchemy import JSON, false
from sqlalchemy.dialects.postgresql import JSONB

load_dotenv()


def database_url():
    # Vercel's Supabase integration provides POSTGRES_URL rather than DATABASE_URL.
    url = (os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL") or "").strip()
    if not url:
        raise RuntimeError("Set DATABASE_URL (or POSTGRES_URL) to a PostgreSQL connection string")
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            url = "postgresql+psycopg://" + url[len(prefix):]
            break
    base, _, query = url.partition("?")
    # Supabase adds supa=..., Prisma-style URLs pgbouncer=true; libpq refuses both.
    query = urlencode([(k, v) for k, v in parse_qsl(query) if k not in ("supa", "pgbouncer")])
    return base + "?" + query if query else base


def connect_args(url):
    # Supabase's transaction pooler (port 6543) cannot keep prepared statements between transactions.
    return {"prepare_threshold": None} if url.startswith("postgresql+psycopg") and urlsplit(url).port == 6543 else {}


url = database_url()
engine = create_engine(url, pool_pre_ping=True, connect_args=connect_args(url))

def database():
    with Session(engine) as session:
        yield session

class Base(DeclarativeBase):
    pass

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    username = Column(String, unique=True, nullable=False)
    digest = Column(String, nullable=False)
    role = Column(String, default="student", nullable=False)
    email = Column(String)
    google_sub = Column(String)
    name = Column(String)
    token_version = Column(Integer, nullable=False, default=0, server_default="0")
    __table_args__ = (UniqueConstraint("google_sub",name="uq_users_google_sub"),)

class LoginAttempt(Base):
    __tablename__ = "login_attempts"
    username = Column(String, primary_key=True)
    failures = Column(Integer, nullable=False, default=0, server_default="0")
    locked_until = Column(DateTime(timezone=True))

class Opportunity(Base):
    __tablename__ = "opportunities"
    id = Column(Integer, primary_key=True)
    owner = Column(ForeignKey("users.id"), nullable=False)
    title = Column(String, nullable=False)
    deadline = Column(Date, nullable=False)
    description = Column(String, nullable=False)
    import_key = Column(String, unique=True)
    discovery = Column(JSON().with_variant(JSONB, "postgresql"))

class Item(Base):
    __tablename__ = "checklist_items"
    id = Column(Integer, primary_key=True)
    opportunity = Column(ForeignKey("opportunities.id", ondelete="CASCADE"), nullable=False)
    label = Column(String, nullable=False)
    mandatory = Column(Boolean, nullable=False)
    __table_args__ = (UniqueConstraint("opportunity","label"),)

class Application(Base):
    __tablename__ = "applications"
    id = Column(Integer, primary_key=True)
    started = Column(Boolean, nullable=False, default=False, server_default=false())
    withdrawn_at = Column(DateTime(timezone=True))
    student = Column(ForeignKey("users.id"), nullable=False)
    opportunity = Column(ForeignKey("opportunities.id", ondelete="CASCADE"), nullable=False)
    __table_args__ = (UniqueConstraint("student","opportunity"),)

class Completed(Base):
    __tablename__ = "completed"
    application = Column(ForeignKey("applications.id", ondelete="CASCADE"), primary_key=True)
    item = Column(ForeignKey("checklist_items.id", ondelete="CASCADE"), primary_key=True)

class GoogleToken(Base):
    __tablename__ = "google_tokens"
    student = Column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    email = Column(String, nullable=False)
    # Encrypted. NULL means Google refused it and the student has to reconnect.
    refresh_token = Column(String)
    scopes = Column(String, nullable=False)
    created = Column(DateTime(timezone=True), nullable=False)

class CalendarEvent(Base):
    __tablename__ = "calendar_events"
    student = Column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    key = Column(String, primary_key=True)
    event_id = Column(String, nullable=False)
    digest = Column(String, nullable=False)
    synced = Column(DateTime(timezone=True), nullable=False)
