"""Wearable device CRUD endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User, WearableDevice
from app.schemas import DeviceCreateRequest, DeviceResponse, DeviceUpdateRequest
from app.security import get_current_user

router = APIRouter(prefix="/api/v1/devices", tags=["Wearable Devices"])


@router.get("", response_model=list[DeviceResponse])
def list_devices(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[WearableDevice]:
    """List wearable devices paired with the current user."""
    stmt = (
        select(WearableDevice)
        .where(WearableDevice.user_id == current_user.id)
        .order_by(WearableDevice.created_at.desc())
    )
    return list(db.scalars(stmt).all())


@router.post("", response_model=DeviceResponse, status_code=status.HTTP_201_CREATED)
def register_device(
    payload: DeviceCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WearableDevice:
    """Pair a new ESP32 wearable device with the authenticated user."""
    device = WearableDevice(
        user_id=current_user.id,
        device_uid=payload.device_uid.strip(),
        name=payload.name,
        firmware_version=payload.firmware_version,
        battery_level=payload.battery_level,
    )
    db.add(device)
    try:
        db.commit()
        db.refresh(device)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A device with this UID is already registered",
        ) from exc
    return device


@router.get("/{device_id}", response_model=DeviceResponse)
def get_device(
    device_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WearableDevice:
    """Retrieve details of a single paired device."""
    device = db.get(WearableDevice, device_id)
    if device is None or device.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Wearable device not found",
        )
    return device


@router.patch("/{device_id}", response_model=DeviceResponse)
def update_device(
    device_id: int,
    payload: DeviceUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WearableDevice:
    """Update wearable device metadata, battery level, or status."""
    device = db.get(WearableDevice, device_id)
    if device is None or device.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Wearable device not found",
        )
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(device, field, value)
    db.commit()
    db.refresh(device)
    return device


@router.delete("/{device_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_device(
    device_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Unpair and remove a wearable device."""
    device = db.get(WearableDevice, device_id)
    if device is None or device.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Wearable device not found",
        )
    db.delete(device)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
