"""Wellbeing diary CRUD endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import MeasurementSession, User, WellbeingEntry
from app.schemas import (
    WellbeingCreateRequest,
    WellbeingResponse,
    WellbeingUpdateRequest,
)
from app.security import get_current_user

router = APIRouter(prefix="/api/v1/wellbeing", tags=["Wellbeing Diary"])


@router.get("", response_model=list[WellbeingResponse])
def list_wellbeing_entries(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[WellbeingEntry]:
    """List wellbeing diary entries for the authenticated user."""
    stmt = (
        select(WellbeingEntry)
        .where(WellbeingEntry.user_id == current_user.id)
        .order_by(WellbeingEntry.entry_date.desc())
    )
    return list(db.scalars(stmt).all())


@router.post("", response_model=WellbeingResponse, status_code=status.HTTP_201_CREATED)
def create_wellbeing_entry(
    payload: WellbeingCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WellbeingEntry:
    """Create a new subjective wellbeing diary entry."""
    if payload.session_id is not None:
        session_obj = db.get(MeasurementSession, payload.session_id)
        if session_obj is None or session_obj.user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Linked measurement session not found",
            )

    entry = WellbeingEntry(
        user_id=current_user.id,
        session_id=payload.session_id,
        entry_date=payload.entry_date,
        mood_score=payload.mood_score,
        stress_level=payload.stress_level,
        sleep_hours=payload.sleep_hours,
        notes=payload.notes,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry


@router.patch("/{entry_id}", response_model=WellbeingResponse)
def update_wellbeing_entry(
    entry_id: int,
    payload: WellbeingUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WellbeingEntry:
    """Update an existing wellbeing diary entry."""
    entry = db.get(WellbeingEntry, entry_id)
    if entry is None or entry.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Wellbeing entry not found",
        )
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(entry, field, value)
    db.commit()
    db.refresh(entry)
    return entry


@router.delete("/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_wellbeing_entry(
    entry_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Delete a wellbeing diary entry."""
    entry = db.get(WellbeingEntry, entry_id)
    if entry is None or entry.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Wellbeing entry not found",
        )
    db.delete(entry)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
