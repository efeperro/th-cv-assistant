"""SQLite metrics logging via SQLAlchemy."""

from __future__ import annotations

import json
from typing import Dict, Optional

from sqlalchemy import Column, DateTime, Float, Integer, String, create_engine, func
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from . import config, utils


class Base(DeclarativeBase):
    pass


class Event(Base):
    __tablename__ = "events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime(timezone=True), default=utils.now_utc)
    consultant = Column(String, nullable=False)
    candidate = Column(String, nullable=False)
    action = Column(String, nullable=False)
    details_json = Column(String, nullable=True)


class CVRecord(Base):
    __tablename__ = "cvs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime(timezone=True), default=utils.now_utc)
    consultant = Column(String, nullable=False)
    candidate = Column(String, nullable=False)
    template = Column(String, nullable=False)
    tokens_input = Column(Integer, nullable=True)
    tokens_output = Column(Integer, nullable=True)
    llm_cost = Column(Float, nullable=True)
    elapsed_seconds = Column(Float, nullable=True)
    manual_baseline_minutes = Column(Integer, nullable=False)
    estimated_time_saved_minutes = Column(Float, nullable=False)
    metadata_json = Column(String, nullable=True)


def _get_engine():
    settings = config.get_settings()
    settings.metrics_db_path.parent.mkdir(parents=True, exist_ok=True)
    return create_engine(f"sqlite:///{settings.metrics_db_path}", future=True)


SessionLocal = sessionmaker(bind=_get_engine(), expire_on_commit=False, future=True)


def init_db() -> None:
    """Create database tables if they don't exist."""
    engine = _get_engine()
    Base.metadata.create_all(engine)


def log_event(
    consultant_email: str,
    candidate_name: str,
    action: str,
    details: Optional[Dict] = None,
) -> None:
    init_db()
    payload = Event(
        consultant=consultant_email,
        candidate=candidate_name,
        action=action,
        details_json=json.dumps(details or {}),
    )
    with SessionLocal() as session:
        session.add(payload)
        session.commit()


def log_cv_generation(
    consultant_email: str,
    candidate_name: str,
    template: str,
    tokens_input: Optional[int],
    tokens_output: Optional[int],
    llm_cost: Optional[float],
    elapsed_seconds: float,
    metadata: Optional[Dict] = None,
) -> None:
    init_db()
    baseline = config.get_settings().baseline_manual_minutes
    estimated_saved = max(0.0, baseline - (elapsed_seconds / 60.0))
    record = CVRecord(
        consultant=consultant_email,
        candidate=candidate_name,
        template=template,
        tokens_input=tokens_input,
        tokens_output=tokens_output,
        llm_cost=llm_cost,
        elapsed_seconds=elapsed_seconds,
        manual_baseline_minutes=baseline,
        estimated_time_saved_minutes=estimated_saved,
        metadata_json=json.dumps(metadata or {}),
    )
    with SessionLocal() as session:
        session.add(record)
        session.commit()


def get_dashboard_metrics() -> Dict[str, float | Dict | list]:
    """Aggregate metrics for UI display."""
    init_db()
    with SessionLocal() as session:
        total_cvs = session.scalar(func.count(CVRecord.id)) or 0
        total_saved = (
            session.scalar(func.sum(CVRecord.estimated_time_saved_minutes)) or 0.0
        )
        top_templates = (
            session.query(CVRecord.template, func.count(CVRecord.id))
            .group_by(CVRecord.template)
            .order_by(func.count(CVRecord.id).desc())
            .limit(3)
            .all()
        )
        recent_events = (
            session.query(Event)
            .order_by(Event.timestamp.desc())
            .limit(5)
            .all()
        )

    return {
        "total_cvs": int(total_cvs),
        "time_saved_minutes": float(total_saved),
        "top_templates": [
            {"template": template, "count": count} for template, count in top_templates
        ],
        "recent_events": [
            {
                "timestamp": event.timestamp.isoformat(),
                "consultant": event.consultant,
                "candidate": event.candidate,
                "action": event.action,
            }
            for event in recent_events
        ],
    }
