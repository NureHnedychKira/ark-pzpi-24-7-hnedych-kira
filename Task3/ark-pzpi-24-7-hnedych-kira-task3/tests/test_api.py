"""Integration tests covering database ORM models and REST API endpoints."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app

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
    """Recreate schema before each test for full isolation."""
    Base.metadata.drop_all(bind=TEST_ENGINE)
    Base.metadata.create_all(bind=TEST_ENGINE)
    app.dependency_overrides[get_db] = _override_get_db
    yield
    app.dependency_overrides.clear()


client = TestClient(app)


def _register_and_headers(email: str = "kira.hnedych@nure.ua") -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Kira Hnedych",
            "locale": "uk",
            "timezone_name": "Europe/Kyiv",
            "unit_system": "metric",
        },
    )
    assert resp.status_code == 201
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_health_and_openapi_spec():
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"

    spec = client.get("/openapi.json")
    assert spec.status_code == 200
    assert "/api/v1/sessions/{session_id}/readings" in spec.json()["paths"]


def test_auth_register_login_and_profile_update():
    headers = _register_and_headers()

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "kira.hnedych@nure.ua", "password": "StrongPassword123!"},
    )
    assert login_resp.status_code == 200
    assert "access_token" in login_resp.json()

    dup_resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": "kira.hnedych@nure.ua",
            "password": "StrongPassword123!",
            "full_name": "Duplicate User",
        },
    )
    assert dup_resp.status_code == 409

    patch_resp = client.patch(
        "/api/v1/auth/me",
        headers=headers,
        json={"locale": "en", "unit_system": "imperial"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["locale"] == "en"
    assert patch_resp.json()["unit_system"] == "imperial"


def test_gdpr_consents_lifecycle():
    headers = _register_and_headers()
    created = client.post(
        "/api/v1/consents",
        headers=headers,
        json={"consent_type": "biometric_processing", "is_granted": True},
    )
    assert created.status_code == 201
    consent_id = created.json()["id"]

    revoked = client.post(f"/api/v1/consents/{consent_id}/revoke", headers=headers)
    assert revoked.status_code == 200
    assert revoked.json()["is_granted"] is False
    assert revoked.json()["revoked_at"] is not None


def test_devices_sessions_and_sensor_readings_flow():
    headers = _register_and_headers()

    dev_resp = client.post(
        "/api/v1/devices",
        headers=headers,
        json={
            "device_uid": "ESP32-PULSE-001",
            "name": "PulseLog Wristband",
            "firmware_version": "1.0.2",
            "battery_level": 92,
        },
    )
    assert dev_resp.status_code == 201
    device_id = dev_resp.json()["id"]

    sess_resp = client.post(
        "/api/v1/sessions",
        headers=headers,
        json={"device_id": device_id},
    )
    assert sess_resp.status_code == 201
    session_id = sess_resp.json()["id"]

    now = datetime.now(timezone.utc)
    batch_resp = client.post(
        f"/api/v1/sessions/{session_id}/readings",
        headers=headers,
        json={
            "readings": [
                {
                    "recorded_at": now.isoformat(),
                    "bpm": 72.0,
                    "ppg_raw": 512.4,
                    "accel_x": 0.02,
                    "accel_y": -0.01,
                    "accel_z": 0.98,
                    "sqi_score": 0.94,
                    "is_artifact": False,
                },
                {
                    "recorded_at": (now + timedelta(seconds=5)).isoformat(),
                    "bpm": 76.0,
                    "ppg_raw": 528.1,
                    "accel_x": 0.05,
                    "accel_y": 0.02,
                    "accel_z": 1.01,
                    "sqi_score": 0.88,
                    "is_artifact": False,
                },
                {
                    "recorded_at": (now + timedelta(seconds=10)).isoformat(),
                    "bpm": 180.0,
                    "ppg_raw": 990.0,
                    "accel_x": 2.4,
                    "accel_y": -1.8,
                    "accel_z": 0.3,
                    "sqi_score": 0.25,
                    "is_artifact": True,
                },
            ]
        },
    )
    assert batch_resp.status_code == 201
    assert len(batch_resp.json()) == 3

    updated_session = client.get(f"/api/v1/sessions/{session_id}", headers=headers)
    assert updated_session.status_code == 200
    body = updated_session.json()
    assert body["avg_bpm"] == 74.0
    assert body["min_bpm"] == 72.0
    assert body["max_bpm"] == 76.0
    assert body["quality_flag"] == "low_quality"

    readings_list = client.get(
        f"/api/v1/sessions/{session_id}/readings",
        headers=headers,
    )
    assert readings_list.status_code == 200
    assert len(readings_list.json()) == 3


def test_wellbeing_and_access_grants():
    headers = _register_and_headers()

    wb_resp = client.post(
        "/api/v1/wellbeing",
        headers=headers,
        json={
            "entry_date": date(2026, 12, 10).isoformat(),
            "mood_score": 4,
            "stress_level": 2,
            "sleep_hours": 7.5,
            "notes": "Спокійний день, легка прогулянка ввечері.",
        },
    )
    assert wb_resp.status_code == 201
    entry_id = wb_resp.json()["id"]

    upd = client.patch(
        f"/api/v1/wellbeing/{entry_id}",
        headers=headers,
        json={"mood_score": 5},
    )
    assert upd.status_code == 200
    assert upd.json()["mood_score"] == 5

    grant_resp = client.post(
        "/api/v1/access-grants",
        headers=headers,
        json={
            "viewer_email": "coach@example.com",
            "scope": "read_history",
            "expires_at": (datetime.now(timezone.utc) + timedelta(days=7)).isoformat(),
        },
    )
    assert grant_resp.status_code == 201
    grant_id = grant_resp.json()["id"]

    rev = client.post(f"/api/v1/access-grants/{grant_id}/revoke", headers=headers)
    assert rev.status_code == 200
    assert rev.json()["is_revoked"] is True
