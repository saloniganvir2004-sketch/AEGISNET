"""SQLAlchemy 2.0 ORM models for persisting failures, recoveries, and experiment runs."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Declarative base for AEGISNET relational models."""


class FailureEventRecord(Base):
    """Persisted network failure event."""

    __tablename__ = "failure_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    failure_type: Mapped[str] = mapped_column(String(32), index=True)
    targets_json: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)
    injected_step: Mapped[int] = mapped_column(Integer, default=0)
    resolved_step: Mapped[int | None] = mapped_column(Integer, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )


class RecoveryEventRecord(Base):
    """Persisted autonomous recovery audit record."""

    __tablename__ = "recovery_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    status: Mapped[str] = mapped_column(String(32), index=True)
    metric_used: Mapped[str] = mapped_column(String(32))
    recovery_time_ms: Mapped[float] = mapped_column(Float)
    pre_availability_pct: Mapped[float] = mapped_column(Float)
    post_availability_pct: Mapped[float] = mapped_column(Float)
    validation_passed: Mapped[bool] = mapped_column(Boolean)
    details_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )


class ExperimentRunRecord(Base):
    """Persisted experiment scenario execution summary."""

    __tablename__ = "experiment_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scenario_id: Mapped[str] = mapped_column(String(64), index=True)
    scenario_name: Mapped[str] = mapped_column(String(128))
    topology_preset: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(32))
    summary_json: Mapped[str] = mapped_column(Text)
    result_path: Mapped[str | None] = mapped_column(String(256), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
