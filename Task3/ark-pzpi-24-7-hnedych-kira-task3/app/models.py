"""SQLAlchemy 2.0 ORM models for the PulseLog health monitoring system."""

from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _utcnow() -> datetime:
    """Return timezone-aware current UTC timestamp."""
    return datetime.now(timezone.utc)


class User(Base):
    """Registered platform user with localization and role settings."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    role: Mapped[str] = mapped_column(String(20), default="user", nullable=False)
    locale: Mapped[str] = mapped_column(String(10), default="uk", nullable=False)
    timezone_name: Mapped[str] = mapped_column(String(64), default="Europe/Kyiv", nullable=False)
    unit_system: Mapped[str] = mapped_column(String(16), default="metric", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    consents: Mapped[list[GdprConsent]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    devices: Mapped[list[WearableDevice]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    sessions: Mapped[list[MeasurementSession]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    wellbeing_entries: Mapped[list[WellbeingEntry]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    daily_aggregates: Mapped[list[DailyAggregate]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    access_grants: Mapped[list[AccessGrant]] = relationship(
        back_populates="owner",
        cascade="all, delete-orphan",
    )
    audit_logs: Mapped[list[AuditLog]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )


class GdprConsent(Base):
    """Explicit user consent record for GDPR-compliant data processing."""

    __tablename__ = "gdpr_consents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    consent_type: Mapped[str] = mapped_column(String(64), nullable=False)
    is_granted: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped[User] = relationship(back_populates="consents")


class WearableDevice(Base):
    """Paired ESP32 wearable device linked to a user profile."""

    __tablename__ = "wearable_devices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    device_uid: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    firmware_version: Mapped[str] = mapped_column(String(32), default="1.0.0", nullable=False)
    battery_level: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="active", nullable=False)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    user: Mapped[User] = relationship(back_populates="devices")
    sessions: Mapped[list[MeasurementSession]] = relationship(
        back_populates="device",
        cascade="all, delete-orphan",
    )


class MeasurementSession(Base):
    """Continuous pulse and motion recording session from a wearable."""

    __tablename__ = "measurement_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    device_id: Mapped[int] = mapped_column(
        ForeignKey("wearable_devices.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="recording", nullable=False)
    avg_bpm: Mapped[float | None] = mapped_column(Float, nullable=True)
    min_bpm: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_bpm: Mapped[float | None] = mapped_column(Float, nullable=True)
    avg_sqi: Mapped[float | None] = mapped_column(Float, nullable=True)
    quality_flag: Mapped[str] = mapped_column(String(24), default="pending", nullable=False)

    user: Mapped[User] = relationship(back_populates="sessions")
    device: Mapped[WearableDevice] = relationship(back_populates="sessions")
    readings: Mapped[list[SensorReading]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
    )
    wellbeing_entries: Mapped[list[WellbeingEntry]] = relationship(
        back_populates="session",
    )


class SensorReading(Base):
    """Individual pulse and IMU motion sample captured during a session."""

    __tablename__ = "sensor_readings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("measurement_sessions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    bpm: Mapped[float] = mapped_column(Float, nullable=False)
    ppg_raw: Mapped[float] = mapped_column(Float, nullable=False)
    accel_x: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    accel_y: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    accel_z: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    sqi_score: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    is_artifact: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    session: Mapped[MeasurementSession] = relationship(back_populates="readings")


class DailyAggregate(Base):
    """Daily physiological summary metrics and gap statistics per user."""

    __tablename__ = "daily_aggregates"
    __table_args__ = (
        UniqueConstraint("user_id", "aggregate_date", name="uq_daily_aggregate_user_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    aggregate_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    resting_bpm: Mapped[float | None] = mapped_column(Float, nullable=True)
    avg_bpm: Mapped[float | None] = mapped_column(Float, nullable=True)
    activity_index: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    valid_sessions_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    missed_windows_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    user: Mapped[User] = relationship(back_populates="daily_aggregates")


class WellbeingEntry(Base):
    """Subjective wellbeing diary record optionally linked to a session."""

    __tablename__ = "wellbeing_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    session_id: Mapped[int | None] = mapped_column(
        ForeignKey("measurement_sessions.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    entry_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    mood_score: Mapped[int] = mapped_column(Integer, nullable=False)
    stress_level: Mapped[int] = mapped_column(Integer, nullable=False)
    sleep_hours: Mapped[float] = mapped_column(Float, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    user: Mapped[User] = relationship(back_populates="wellbeing_entries")
    session: Mapped[MeasurementSession | None] = relationship(back_populates="wellbeing_entries")


class AccessGrant(Base):
    """Delegated read-only history access granted to a trusted viewer."""

    __tablename__ = "access_grants"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    owner_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    viewer_email: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    scope: Mapped[str] = mapped_column(String(64), default="read_history", nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    owner: Mapped[User] = relationship(back_populates="access_grants")


class AuditLog(Base):
    """Audit trail of security-relevant and administrative operations."""

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    action: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    details: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    user: Mapped[User | None] = relationship(back_populates="audit_logs")
