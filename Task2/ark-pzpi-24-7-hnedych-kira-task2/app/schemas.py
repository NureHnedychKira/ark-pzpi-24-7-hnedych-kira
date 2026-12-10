"""Pydantic v2 request and response schemas for the PulseLog REST API."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# --- Auth & User ---
class UserRegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=150)
    locale: str = Field(default="uk", pattern="^(uk|en)$")
    timezone_name: str = Field(default="Europe/Kyiv", max_length=64)
    unit_system: str = Field(default="metric", pattern="^(metric|imperial)$")


class UserLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserProfileUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    locale: str | None = Field(default=None, pattern="^(uk|en)$")
    timezone_name: str | None = Field(default=None, max_length=64)
    unit_system: str | None = Field(default=None, pattern="^(metric|imperial)$")


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    full_name: str
    role: str
    locale: str
    timezone_name: str
    unit_system: str
    is_active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


# --- GDPR Consents ---
class ConsentCreateRequest(BaseModel):
    consent_type: str = Field(min_length=2, max_length=64)
    is_granted: bool = True


class ConsentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    consent_type: str
    is_granted: bool
    granted_at: datetime
    revoked_at: datetime | None


# --- Wearable Devices ---
class DeviceCreateRequest(BaseModel):
    device_uid: str = Field(min_length=4, max_length=64)
    name: str = Field(min_length=2, max_length=120)
    firmware_version: str = Field(default="1.0.0", max_length=32)
    battery_level: int = Field(default=100, ge=0, le=100)


class DeviceUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    firmware_version: str | None = Field(default=None, max_length=32)
    battery_level: int | None = Field(default=None, ge=0, le=100)
    status: str | None = Field(default=None, pattern="^(active|inactive|maintenance)$")


class DeviceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    device_uid: str
    name: str
    firmware_version: str
    battery_level: int
    status: str
    last_sync_at: datetime | None
    created_at: datetime


# --- Measurement Sessions & Sensor Readings ---
class SessionCreateRequest(BaseModel):
    device_id: int
    started_at: datetime | None = None


class SessionUpdateRequest(BaseModel):
    ended_at: datetime | None = None
    status: str | None = Field(default=None, pattern="^(recording|completed|flagged)$")
    quality_flag: str | None = Field(default=None, pattern="^(pending|good|low_quality)$")


class SessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    device_id: int
    started_at: datetime
    ended_at: datetime | None
    status: str
    avg_bpm: float | None
    min_bpm: float | None
    max_bpm: float | None
    avg_sqi: float | None
    quality_flag: str


class SensorReadingCreateItem(BaseModel):
    recorded_at: datetime
    bpm: float = Field(ge=25.0, le=240.0)
    ppg_raw: float
    accel_x: float = 0.0
    accel_y: float = 0.0
    accel_z: float = 1.0
    sqi_score: float = Field(default=1.0, ge=0.0, le=1.0)
    is_artifact: bool = False


class SensorReadingBatchRequest(BaseModel):
    readings: list[SensorReadingCreateItem] = Field(min_length=1, max_length=1000)


class SensorReadingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: int
    recorded_at: datetime
    bpm: float
    ppg_raw: float
    accel_x: float
    accel_y: float
    accel_z: float
    sqi_score: float
    is_artifact: bool


# --- Wellbeing Diary ---
class WellbeingCreateRequest(BaseModel):
    entry_date: date
    session_id: int | None = None
    mood_score: int = Field(ge=1, le=5)
    stress_level: int = Field(ge=1, le=5)
    sleep_hours: float = Field(ge=0.0, le=24.0)
    notes: str | None = Field(default=None, max_length=2000)


class WellbeingUpdateRequest(BaseModel):
    mood_score: int | None = Field(default=None, ge=1, le=5)
    stress_level: int | None = Field(default=None, ge=1, le=5)
    sleep_hours: float | None = Field(default=None, ge=0.0, le=24.0)
    notes: str | None = Field(default=None, max_length=2000)


class WellbeingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    session_id: int | None
    entry_date: date
    mood_score: int
    stress_level: int
    sleep_hours: float
    notes: str | None
    created_at: datetime


# --- Daily Aggregates & Access Grants ---
class DailyAggregateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    aggregate_date: date
    resting_bpm: float | None
    avg_bpm: float | None
    activity_index: float
    valid_sessions_count: int
    missed_windows_count: int
    updated_at: datetime


class AccessGrantCreateRequest(BaseModel):
    viewer_email: EmailStr
    scope: str = Field(default="read_history", pattern="^(read_history|read_summary)$")
    expires_at: datetime


class AccessGrantResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    owner_user_id: int
    viewer_email: EmailStr
    scope: str
    expires_at: datetime
    is_revoked: bool
    created_at: datetime
