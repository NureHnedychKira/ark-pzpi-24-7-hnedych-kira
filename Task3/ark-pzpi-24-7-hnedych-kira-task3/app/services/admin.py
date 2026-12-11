"""Administration services: backups, export/import, GDPR, and TLS certificates."""

from __future__ import annotations

import csv
import hashlib
import io
import json
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AuditLog,
    DailyAggregate,
    GdprConsent,
    MeasurementSession,
    SensorReading,
    User,
    WearableDevice,
    WellbeingEntry,
)

# In-memory TLS certificate registry (for runtime rotation and status checks)
_CERTIFICATE_REGISTRY: dict[str, dict[str, str]] = {
    "primary": {
        "common_name": "api.pulselog.local",
        "issuer": "PulseLog Internal CA",
        "valid_from": "2026-01-01T00:00:00Z",
        "valid_until": "2027-01-01T00:00:00Z",
        "fingerprint_sha256": hashlib.sha256(b"pulselog-primary-cert-v1").hexdigest(),
        "status": "active",
    }
}


def record_audit_event(
    db: Session,
    user_id: int | None,
    action: str,
    entity_type: str,
    entity_id: str | None = None,
    details: str | None = None,
) -> AuditLog:
    """Persist an administrative or security audit event."""
    entry = AuditLog(
        user_id=user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        details=details,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry


def create_database_backup(db: Session, admin_user_id: int) -> dict[str, object]:
    """Serialize core tables into a checksummed JSON backup snapshot."""
    users = list(db.scalars(select(User)).all())
    devices = list(db.scalars(select(WearableDevice)).all())
    sessions = list(db.scalars(select(MeasurementSession)).all())
    aggregates = list(db.scalars(select(DailyAggregate)).all())

    snapshot = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "counts": {
            "users": len(users),
            "wearable_devices": len(devices),
            "measurement_sessions": len(sessions),
            "daily_aggregates": len(aggregates),
        },
        "users": [
            {
                "id": u.id,
                "email": u.email,
                "full_name": u.full_name,
                "role": u.role,
                "locale": u.locale,
                "timezone_name": u.timezone_name,
                "unit_system": u.unit_system,
                "is_active": u.is_active,
            }
            for u in users
        ],
        "wearable_devices": [
            {
                "id": d.id,
                "user_id": d.user_id,
                "device_uid": d.device_uid,
                "name": d.name,
                "firmware_version": d.firmware_version,
                "status": d.status,
            }
            for d in devices
        ],
        "daily_aggregates": [
            {
                "user_id": a.user_id,
                "aggregate_date": a.aggregate_date.isoformat(),
                "resting_bpm": a.resting_bpm,
                "avg_bpm": a.avg_bpm,
                "activity_index": a.activity_index,
                "valid_sessions_count": a.valid_sessions_count,
                "missed_windows_count": a.missed_windows_count,
            }
            for a in aggregates
        ],
    }

    canonical_json = json.dumps(snapshot, sort_keys=True, ensure_ascii=False)
    checksum = hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()

    record_audit_event(
        db,
        user_id=admin_user_id,
        action="admin.backup.create",
        entity_type="database",
        details=f"SHA-256={checksum[:16]}...",
    )
    return {"checksum_sha256": checksum, "snapshot": snapshot}


def export_aggregates_csv(db: Session) -> str:
    """Export all daily aggregates as a UTF-8 CSV string."""
    aggregates = list(
        db.scalars(
            select(DailyAggregate).order_by(DailyAggregate.aggregate_date.desc())
        ).all()
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "user_id",
            "aggregate_date",
            "resting_bpm",
            "avg_bpm",
            "activity_index",
            "valid_sessions_count",
            "missed_windows_count",
        ]
    )
    for agg in aggregates:
        writer.writerow(
            [
                agg.user_id,
                agg.aggregate_date.isoformat(),
                agg.resting_bpm,
                agg.avg_bpm,
                agg.activity_index,
                agg.valid_sessions_count,
                agg.missed_windows_count,
            ]
        )
    return buf.getvalue()


def import_system_settings_and_aggregates(
    db: Session,
    admin_user_id: int,
    records: list[dict[str, object]],
) -> int:
    """Import or update daily aggregate records from a JSON payload."""
    imported = 0
    for item in records:
        uid = int(item["user_id"])
        agg_date = date.fromisoformat(str(item["aggregate_date"]))
        existing = db.scalar(
            select(DailyAggregate).where(
                DailyAggregate.user_id == uid,
                DailyAggregate.aggregate_date == agg_date,
            )
        )
        if existing is None:
            existing = DailyAggregate(user_id=uid, aggregate_date=agg_date)
            db.add(existing)
        existing.resting_bpm = float(item["resting_bpm"]) if item.get("resting_bpm") is not None else None
        existing.avg_bpm = float(item["avg_bpm"]) if item.get("avg_bpm") is not None else None
        existing.activity_index = float(item.get("activity_index", 0.0))
        existing.valid_sessions_count = int(item.get("valid_sessions_count", 0))
        existing.missed_windows_count = int(item.get("missed_windows_count", 0))
        existing.updated_at = datetime.now(timezone.utc)
        imported += 1

    db.commit()
    record_audit_event(
        db,
        user_id=admin_user_id,
        action="admin.data.import",
        entity_type="daily_aggregates",
        details=f"Imported {imported} records",
    )
    return imported


def export_user_gdpr_package(db: Session, user: User) -> dict[str, object]:
    """Assemble a complete GDPR personal data export package for one user."""
    consents = list(
        db.scalars(select(GdprConsent).where(GdprConsent.user_id == user.id)).all()
    )
    devices = list(
        db.scalars(select(WearableDevice).where(WearableDevice.user_id == user.id)).all()
    )
    sessions = list(
        db.scalars(
            select(MeasurementSession).where(MeasurementSession.user_id == user.id)
        ).all()
    )
    wellbeing = list(
        db.scalars(
            select(WellbeingEntry).where(WellbeingEntry.user_id == user.id)
        ).all()
    )
    readings_count = len(
        list(
            db.scalars(
                select(SensorReading.id)
                .join(MeasurementSession, SensorReading.session_id == MeasurementSession.id)
                .where(MeasurementSession.user_id == user.id)
            ).all()
        )
    )

    return {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "profile": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "locale": user.locale,
            "timezone_name": user.timezone_name,
            "unit_system": user.unit_system,
        },
        "consents": [
            {"consent_type": c.consent_type, "is_granted": c.is_granted}
            for c in consents
        ],
        "devices": [
            {"device_uid": d.device_uid, "name": d.name, "status": d.status}
            for d in devices
        ],
        "sessions_count": len(sessions),
        "sensor_readings_count": readings_count,
        "wellbeing_entries": [
            {
                "entry_date": w.entry_date.isoformat(),
                "mood_score": w.mood_score,
                "stress_level": w.stress_level,
                "sleep_hours": w.sleep_hours,
                "notes": w.notes,
            }
            for w in wellbeing
        ],
    }


def list_certificates() -> list[dict[str, str]]:
    """Return metadata for registered TLS certificates."""
    return [{"alias": k, **v} for k, v in _CERTIFICATE_REGISTRY.items()]


def rotate_certificate(
    db: Session,
    admin_user_id: int,
    alias: str,
    common_name: str,
    issuer: str,
    validity_days: int = 365,
) -> dict[str, str]:
    """Register or rotate a TLS certificate metadata record."""
    now = datetime.now(timezone.utc)
    fingerprint = hashlib.sha256(
        f"{alias}:{common_name}:{issuer}:{now.isoformat()}".encode("utf-8")
    ).hexdigest()
    cert = {
        "common_name": common_name,
        "issuer": issuer,
        "valid_from": now.isoformat(),
        "valid_until": (now + timedelta(days=validity_days)).isoformat(),
        "fingerprint_sha256": fingerprint,
        "status": "active",
    }
    _CERTIFICATE_REGISTRY[alias] = cert
    record_audit_event(
        db,
        user_id=admin_user_id,
        action="admin.certificate.rotate",
        entity_type="tls_certificate",
        entity_id=alias,
        details=f"CN={common_name}, SHA256={fingerprint[:16]}...",
    )
    return {"alias": alias, **cert}
