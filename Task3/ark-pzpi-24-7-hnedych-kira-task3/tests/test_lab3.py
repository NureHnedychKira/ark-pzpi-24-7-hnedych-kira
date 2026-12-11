"""Tests for Lab 3 business logic, i18n, GDPR export, and admin functions."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.models import DailyAggregate, User
from app.security import create_access_token
from app.services.analytics import evaluate_reading_quality

TEST_ENGINE = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(
    bind=TEST_ENGINE,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
)


def _override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(autouse=True)
def reset_database():
    Base.metadata.drop_all(bind=TEST_ENGINE)
    Base.metadata.create_all(bind=TEST_ENGINE)
    app.dependency_overrides[get_db] = _override_get_db
    yield
    app.dependency_overrides.clear()


client = TestClient(app)


def _register(email: str, locale: str = "uk", unit_system: str = "metric") -> tuple[int, dict[str, str]]:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Kira Hnedych",
            "locale": locale,
            "timezone_name": "Europe/Kyiv",
            "unit_system": unit_system,
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    return data["user"]["id"], {"Authorization": f"Bearer {data['access_token']}"}


def _promote_to_admin(user_id: int) -> dict[str, str]:
    with TestingSessionLocal() as db:
        user = db.get(User, user_id)
        assert user is not None
        user.role = "admin"
        db.commit()
    token = create_access_token(user_id=user_id, role="admin")
    return {"Authorization": f"Bearer {token}"}


def test_sqi_and_motion_artifact_math():
    clean = evaluate_reading_quality(
        bpm=70.0,
        ppg_raw=520.0,
        accel_x=0.02,
        accel_y=-0.03,
        accel_z=1.01,
        reported_sqi=0.95,
        reported_artifact=False,
    )
    assert clean.is_artifact is False
    assert clean.computed_sqi >= 0.9

    noisy = evaluate_reading_quality(
        bpm=75.0,
        ppg_raw=520.0,
        accel_x=2.2,
        accel_y=1.5,
        accel_z=0.4,
        reported_sqi=0.90,
        reported_artifact=False,
    )
    assert noisy.is_artifact is True
    assert noisy.computed_sqi < 0.65


def test_recompute_aggregate_trends_and_summary():
    user_id, headers = _register("kira.hnedych@nure.ua")

    dev = client.post(
        "/api/v1/devices",
        headers=headers,
        json={"device_uid": "ESP32-LAB3-01", "name": "PulseLog Band"},
    )
    assert dev.status_code == 201
    device_id = dev.json()["id"]

    today = date.today()
    start_dt = datetime.combine(today, datetime.min.time(), tzinfo=timezone.utc) + timedelta(hours=9)
    sess = client.post(
        "/api/v1/sessions",
        headers=headers,
        json={"device_id": device_id, "started_at": start_dt.isoformat()},
    )
    assert sess.status_code == 201
    session_id = sess.json()["id"]

    # Upload 3 valid readings + 1 motion-artifact reading
    batch = client.post(
        f"/api/v1/sessions/{session_id}/readings",
        headers=headers,
        json={
            "readings": [
                {
                    "recorded_at": start_dt.isoformat(),
                    "bpm": 64.0,
                    "ppg_raw": 510.0,
                    "accel_x": 0.01,
                    "accel_y": 0.02,
                    "accel_z": 1.0,
                    "sqi_score": 0.96,
                },
                {
                    "recorded_at": (start_dt + timedelta(seconds=10)).isoformat(),
                    "bpm": 72.0,
                    "ppg_raw": 525.0,
                    "accel_x": 0.05,
                    "accel_y": 0.04,
                    "accel_z": 1.02,
                    "sqi_score": 0.92,
                },
                {
                    "recorded_at": (start_dt + timedelta(seconds=20)).isoformat(),
                    "bpm": 80.0,
                    "ppg_raw": 540.0,
                    "accel_x": 0.12,
                    "accel_y": -0.05,
                    "accel_z": 1.05,
                    "sqi_score": 0.90,
                },
                {
                    "recorded_at": (start_dt + timedelta(seconds=30)).isoformat(),
                    "bpm": 195.0,
                    "ppg_raw": 1023.0,
                    "accel_x": 2.8,
                    "accel_y": -1.9,
                    "accel_z": 0.2,
                    "sqi_score": 0.85,
                },
            ]
        },
    )
    assert batch.status_code == 201
    assert batch.json()[3]["is_artifact"] is True

    # Recompute daily aggregate for today
    agg = client.post(f"/api/v1/analytics/recompute?target_date={today.isoformat()}", headers=headers)
    assert agg.status_code == 200
    assert agg.json()["avg_bpm"] == 72.0
    assert agg.json()["resting_bpm"] is not None
    assert agg.json()["missed_windows_count"] == 3

    # Seed 3 prior baseline days to test z-score trend detection
    with TestingSessionLocal() as db:
        for offset, bpm_val in ((3, 70.0), (2, 71.0), (1, 72.0)):
            db.add(
                DailyAggregate(
                    user_id=user_id,
                    aggregate_date=today - timedelta(days=offset),
                    resting_bpm=bpm_val - 6.0,
                    avg_bpm=bpm_val,
                    activity_index=15.0,
                    valid_sessions_count=2,
                    missed_windows_count=2,
                )
            )
        db.commit()

    trends = client.get("/api/v1/analytics/trends?window_days=14", headers=headers)
    assert trends.status_code == 200
    assert trends.json()["status"] == "normal"
    assert trends.json()["days_analyzed"] == 4

    # Diary summary
    summary = client.get(
        f"/api/v1/analytics/summary?start_date={(today - timedelta(days=3)).isoformat()}&end_date={today.isoformat()}",
        headers=headers,
    )
    assert summary.status_code == 200
    assert session_id in summary.json()["referenced_session_ids"]
    assert "PulseLog" in summary.json()["summary_text"]


def test_i18n_and_gdpr_export():
    _, headers = _register("en.user@nure.ua", locale="en", unit_system="imperial")

    preview = client.get(
        "/api/v1/analytics/i18n/preview?distance_km=10.0&temp_celsius=37.0",
        headers=headers,
    )
    assert preview.status_code == 200
    body = preview.json()
    assert body["distance"]["unit"] == "mi"
    assert body["temperature"]["unit"] == "F"
    assert body["temperature"]["value"] == 98.6

    gdpr = client.get("/api/v1/analytics/gdpr/export", headers=headers)
    assert gdpr.status_code == 200
    assert gdpr.json()["profile"]["email"] == "en.user@nure.ua"


def test_admin_rbac_backup_export_import_and_certificates():
    user_id, user_headers = _register("user@nure.ua")
    admin_id, _ = _register("admin@nure.ua")
    admin_headers = _promote_to_admin(admin_id)

    # Regular user is blocked (403)
    denied = client.get("/api/v1/admin/users", headers=user_headers)
    assert denied.status_code == 403

    # Admin lists and deactivates user
    users = client.get("/api/v1/admin/users", headers=admin_headers)
    assert users.status_code == 200
    assert len(users.json()) == 2

    deact = client.patch(
        f"/api/v1/admin/users/{user_id}",
        headers=admin_headers,
        json={"is_active": False},
    )
    assert deact.status_code == 200
    assert deact.json()["is_active"] is False

    # Import aggregates, export CSV, create SHA-256 backup
    imp = client.post(
        "/api/v1/admin/import",
        headers=admin_headers,
        json={
            "records": [
                {
                    "user_id": user_id,
                    "aggregate_date": "2026-12-09",
                    "resting_bpm": 62.0,
                    "avg_bpm": 73.5,
                    "activity_index": 24.0,
                    "valid_sessions_count": 3,
                    "missed_windows_count": 1,
                }
            ]
        },
    )
    assert imp.status_code == 200
    assert imp.json()["imported_records"] == 1

    csv_resp = client.get("/api/v1/admin/export/csv", headers=admin_headers)
    assert csv_resp.status_code == 200
    assert "2026-12-09" in csv_resp.text

    backup = client.post("/api/v1/admin/backup", headers=admin_headers)
    assert backup.status_code == 200
    assert len(backup.json()["checksum_sha256"]) == 64

    # TLS certificate rotation + audit log verification
    rot = client.post(
        "/api/v1/admin/certificates/rotate",
        headers=admin_headers,
        json={"alias": "primary", "common_name": "api.pulselog.nure.ua"},
    )
    assert rot.status_code == 200
    assert rot.json()["common_name"] == "api.pulselog.nure.ua"

    certs = client.get("/api/v1/admin/certificates", headers=admin_headers)
    assert certs.status_code == 200
    assert any(c["common_name"] == "api.pulselog.nure.ua" for c in certs.json())

    logs = client.get("/api/v1/admin/audit-logs", headers=admin_headers)
    assert logs.status_code == 200
    actions = {item["action"] for item in logs.json()}
    assert {"admin.user.update", "admin.data.import", "admin.backup.create", "admin.certificate.rotate"}.issubset(actions)
