"""GDPR consent management endpoints."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import GdprConsent, User
from app.schemas import ConsentCreateRequest, ConsentResponse
from app.security import get_current_user

router = APIRouter(prefix="/api/v1/consents", tags=["GDPR Consents"])


@router.get("", response_model=list[ConsentResponse])
def list_consents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[GdprConsent]:
    """List all GDPR consent records for the authenticated user."""
    stmt = (
        select(GdprConsent)
        .where(GdprConsent.user_id == current_user.id)
        .order_by(GdprConsent.granted_at.desc())
    )
    return list(db.scalars(stmt).all())


@router.post("", response_model=ConsentResponse, status_code=status.HTTP_201_CREATED)
def grant_consent(
    payload: ConsentCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GdprConsent:
    """Record a new GDPR data processing consent."""
    consent = GdprConsent(
        user_id=current_user.id,
        consent_type=payload.consent_type,
        is_granted=payload.is_granted,
        revoked_at=None if payload.is_granted else datetime.now(timezone.utc),
    )
    db.add(consent)
    db.commit()
    db.refresh(consent)
    return consent


@router.post("/{consent_id}/revoke", response_model=ConsentResponse)
def revoke_consent(
    consent_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GdprConsent:
    """Revoke a previously granted GDPR consent."""
    consent = db.get(GdprConsent, consent_id)
    if consent is None or consent.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Consent record not found",
        )
    consent.is_granted = False
    consent.revoked_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(consent)
    return consent
