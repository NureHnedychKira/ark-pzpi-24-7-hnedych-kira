"""Measurement session and sensor reading batch endpoints."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import MeasurementSession, SensorReading, User, WearableDevice
from app.schemas import (
    SensorReadingBatchRequest,
    SensorReadingResponse,
    SessionCreateRequest,
    SessionResponse,
    SessionUpdateRequest,
)
from app.security import get_current_user
from app.services.analytics import evaluate_reading_quality

router = APIRouter(prefix="/api/v1/sessions", tags=["Measurement Sessions & Readings"])


def _get_owned_session(
    session_id: int,
    current_user: User,
    db: Session,
) -> MeasurementSession:
    """Fetch a measurement session and enforce ownership."""
    session_obj = db.get(MeasurementSession, session_id)
    if session_obj is None or session_obj.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Measurement session not found",
        )
    return session_obj


@router.get("", response_model=list[SessionResponse])
def list_sessions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MeasurementSession]:
    """List measurement sessions for the current user ordered by start time."""
    stmt = (
        select(MeasurementSession)
        .where(MeasurementSession.user_id == current_user.id)
        .order_by(MeasurementSession.started_at.desc())
    )
    return list(db.scalars(stmt).all())


@router.post("", response_model=SessionResponse, status_code=status.HTTP_201_CREATED)
def create_session(
    payload: SessionCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MeasurementSession:
    """Start a new measurement session for an owned wearable device."""
    device = db.get(WearableDevice, payload.device_id)
    if device is None or device.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Wearable device not found",
        )

    session_obj = MeasurementSession(
        user_id=current_user.id,
        device_id=device.id,
        started_at=payload.started_at or datetime.now(timezone.utc),
    )
    db.add(session_obj)
    db.commit()
    db.refresh(session_obj)
    return session_obj


@router.get("/{session_id}", response_model=SessionResponse)
def get_session(
    session_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MeasurementSession:
    """Retrieve summary metadata for a measurement session."""
    return _get_owned_session(session_id, current_user, db)


@router.patch("/{session_id}", response_model=SessionResponse)
def update_session(
    session_id: int,
    payload: SessionUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MeasurementSession:
    """Update status, end timestamp, or quality flag of a measurement session."""
    session_obj = _get_owned_session(session_id, current_user, db)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(session_obj, field, value)
    db.commit()
    db.refresh(session_obj)
    return session_obj


@router.delete("/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_session(
    session_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Delete a measurement session and all associated sensor readings."""
    session_obj = _get_owned_session(session_id, current_user, db)
    db.delete(session_obj)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{session_id}/readings",
    response_model=list[SensorReadingResponse],
    status_code=status.HTTP_201_CREATED,
)
def upload_sensor_readings(
    session_id: int,
    payload: SensorReadingBatchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[SensorReading]:
    """Store a batch of pulse and IMU sensor readings and refresh session stats."""
    session_obj = _get_owned_session(session_id, current_user, db)
    created: list[SensorReading] = []

    for item in payload.readings:
        quality = evaluate_reading_quality(
            bpm=item.bpm,
            ppg_raw=item.ppg_raw,
            accel_x=item.accel_x,
            accel_y=item.accel_y,
            accel_z=item.accel_z,
            reported_sqi=item.sqi_score,
            reported_artifact=item.is_artifact,
        )
        reading = SensorReading(
            session_id=session_obj.id,
            recorded_at=item.recorded_at,
            bpm=item.bpm,
            ppg_raw=item.ppg_raw,
            accel_x=item.accel_x,
            accel_y=item.accel_y,
            accel_z=item.accel_z,
            sqi_score=quality.computed_sqi,
            is_artifact=quality.is_artifact,
        )
        db.add(reading)
        created.append(reading)

    db.flush()

    all_readings = list(
        db.scalars(
            select(SensorReading).where(SensorReading.session_id == session_obj.id)
        ).all()
    )
    valid = [r for r in all_readings if not r.is_artifact]
    if valid:
        bpms = [r.bpm for r in valid]
        session_obj.avg_bpm = round(sum(bpms) / len(bpms), 2)
        session_obj.min_bpm = min(bpms)
        session_obj.max_bpm = max(bpms)
    if all_readings:
        avg_sqi = sum(r.sqi_score for r in all_readings) / len(all_readings)
        session_obj.avg_sqi = round(avg_sqi, 3)
        session_obj.quality_flag = "good" if avg_sqi >= 0.7 else "low_quality"

    device = db.get(WearableDevice, session_obj.device_id)
    if device is not None:
        device.last_sync_at = datetime.now(timezone.utc)

    db.commit()
    for reading in created:
        db.refresh(reading)
    return created


@router.get("/{session_id}/readings", response_model=list[SensorReadingResponse])
def list_sensor_readings(
    session_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[SensorReading]:
    """List raw sensor readings belonging to a measurement session."""
    session_obj = _get_owned_session(session_id, current_user, db)
    stmt = (
        select(SensorReading)
        .where(SensorReading.session_id == session_obj.id)
        .order_by(SensorReading.recorded_at.asc())
    )
    return list(db.scalars(stmt).all())
