from sqlalchemy import Column, Integer, String, ForeignKey, DateTime, Boolean, JSON
from sqlalchemy.dialects.postgresql import JSONB
from db.models import Base

payload = JSON().with_variant(JSONB(), "postgresql")
stamp = DateTime(timezone=True)


class Profile(Base):
    __tablename__ = "scout_profiles"
    student = Column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    data = Column(payload, nullable=False)


class Mission(Base):
    __tablename__ = "scout_missions"
    id = Column(Integer, primary_key=True)
    student = Column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title = Column(String, nullable=False)
    goal = Column(String, nullable=False)
    criteria = Column(payload, nullable=False)
    active = Column(Boolean, nullable=False, default=True)
    created = Column(stamp, nullable=False)
    next_at = Column(stamp, nullable=False, index=True)
    last_at = Column(stamp)


class Run(Base):
    __tablename__ = "scout_runs"
    id = Column(Integer, primary_key=True)
    mission = Column(ForeignKey("scout_missions.id", ondelete="CASCADE"), index=True)
    # Only a running job holds its unique slot. NULL permits unlimited history.
    slot = Column(String, unique=True)
    status = Column(String, nullable=False)
    started = Column(stamp, nullable=False)
    finished = Column(stamp)
    events = Column(payload, nullable=False, default=list)
    brief = Column(payload, nullable=False, default=dict)


class Finding(Base):
    __tablename__ = "scout_findings"
    mission = Column(
        ForeignKey("scout_missions.id", ondelete="CASCADE"), primary_key=True
    )
    opportunity = Column(
        ForeignKey("opportunities.id", ondelete="CASCADE"), primary_key=True
    )
    ignored = Column(Boolean, nullable=False, default=False)
    unread = Column(Boolean, nullable=False, default=True)
    relevant = Column(Boolean, nullable=False, default=True)
    snapshot = Column(payload, nullable=False)
    change = Column(payload, nullable=False, default=dict)


class Usage(Base):
    __tablename__ = "scout_usage"
    id = Column(Integer, primary_key=True)
    day = Column(String, index=True, nullable=False)
    model = Column(String, nullable=False)
    digest = Column(String, index=True, nullable=False)
    result = Column(payload)
    metrics = Column(payload, nullable=False)
