"""SQLAlchemy models for NOVA metrics, alerts, and configuration."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Host(Base):
    """A monitored host/node in the NOVA cluster."""

    __tablename__ = "hosts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    display_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    hostname: Mapped[str | None] = mapped_column(String(255), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)  # IPv4 or IPv6
    os_type: Mapped[str | None] = mapped_column(String(60), nullable=True)
    os_version: Mapped[str | None] = mapped_column(String(120), nullable=True)
    cpu_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    memory_total: Mapped[int | None] = mapped_column(Integer, nullable=True)
    disk_total: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_seen: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    registered_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow_naive, nullable=False)
    # Relationships
    snapshots: Mapped[list["SystemSnapshot"]] = relationship("SystemSnapshot", back_populates="host", lazy="dynamic")
    alerts: Mapped[list["Alert"]] = relationship("Alert", back_populates="host", lazy="dynamic")
    process_samples: Mapped[list["ProcessSample"]] = relationship("ProcessSample", back_populates="host", lazy="dynamic")


class SystemSnapshot(Base):
    """One time-series row of system metrics."""

    __tablename__ = "system_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    host_id: Mapped[int] = mapped_column(ForeignKey("hosts.id"), nullable=False, index=True)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime, default=_utcnow_naive, index=True, nullable=False
    )
    cpu_percent: Mapped[float] = mapped_column(Float, nullable=False)
    memory_total: Mapped[int] = mapped_column(Integer, nullable=False)
    memory_available: Mapped[int] = mapped_column(Integer, nullable=False)
    memory_percent: Mapped[float] = mapped_column(Float, nullable=False)
    disk_total: Mapped[int] = mapped_column(Integer, nullable=False)
    disk_used: Mapped[int] = mapped_column(Integer, nullable=False)
    disk_percent: Mapped[float] = mapped_column(Float, nullable=False)
    network_sent: Mapped[int] = mapped_column(Integer, nullable=False)
    network_recv: Mapped[int] = mapped_column(Integer, nullable=False)
    uptime_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    process_count: Mapped[int] = mapped_column(Integer, nullable=False)
    cpu_count: Mapped[int] = mapped_column(Integer, nullable=False)
    platform: Mapped[str] = mapped_column(String(120), nullable=False)
    payload: Mapped[str | None] = mapped_column(Text, nullable=True)  # extra JSON
    # Relationship
    host: Mapped["Host"] = relationship("Host", back_populates="snapshots")


class Alert(Base):
    """An alert raised by the alerting engine."""

    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    host_id: Mapped[int] = mapped_column(ForeignKey("hosts.id"), nullable=False, index=True)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime, default=_utcnow_naive, index=True, nullable=False
    )
    rule_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(20), nullable=False)  # info/warning/critical
    message: Mapped[str] = mapped_column(Text, nullable=False)
    metric_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    threshold: Mapped[float | None] = mapped_column(Float, nullable=True)
    acknowledged: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    acknowledged_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    dedup_key: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    # Relationship
    host: Mapped["Host"] = relationship("Host", back_populates="alerts")


class ProcessSample(Base):
    """Per-process snapshot (top consumers) stored periodically."""

    __tablename__ = "process_samples"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    host_id: Mapped[int] = mapped_column(ForeignKey("hosts.id"), nullable=False, index=True)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime, default=_utcnow_naive, index=True, nullable=False
    )
    pid: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    cpu_percent: Mapped[float] = mapped_column(Float, nullable=False)
    memory_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    memory_percent: Mapped[float] = mapped_column(Float, nullable=False)
    # Relationship
    host: Mapped["Host"] = relationship("Host", back_populates="process_samples")
