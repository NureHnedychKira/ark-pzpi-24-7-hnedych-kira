"""Daily aggregate retrieval and history access grant endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AccessGrant, DailyAggregate, User
from app.schemas import (
    AccessGrantCreateRequest,
    AccessGrantResponse,
    DailyAggregateResponse,
)
from app.security import get_current_user

router = APIRouter(prefix="/api/v1", tags=["Aggregates & Access Control"])


@router.get("/aggregates", response_model=list[DailyAggregateResponse])
def list_daily_aggregates(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DailyAggregate]:
    """List daily physiological aggregates for the current user."""
    stmt = (
        select(DailyAggregate)
        .where(DailyAggregate.user_id == current_user.id)
        .order_by(DailyAggregate.aggregate_date.desc())
    )
    return list(db.scalars(stmt).all())


@router.get("/access-grants", response_model=list[AccessGrantResponse])
def list_access_grants(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AccessGrant]:
    """List delegated history access grants issued by the current user."""
    stmt = (
        select(AccessGrant)
        .where(AccessGrant.owner_user_id == current_user.id)
        .order_by(AccessGrant.created_at.desc())
    )
    return list(db.scalars(stmt).all())


@router.post(
    "/access-grants",
    response_model=AccessGrantResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_access_grant(
    payload: AccessGrantCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AccessGrant:
    """Grant temporary read access to measurement history for a trusted viewer."""
    grant = AccessGrant(
        owner_user_id=current_user.id,
        viewer_email=payload.viewer_email.lower(),
        scope=payload.scope,
        expires_at=payload.expires_at,
    )
    db.add(grant)
    db.commit()
    db.refresh(grant)
    return grant


@router.post("/access-grants/{grant_id}/revoke", response_model=AccessGrantResponse)
def revoke_access_grant(
    grant_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AccessGrant:
    """Revoke a previously created history access grant."""
    grant = db.get(AccessGrant, grant_id)
    if grant is None or grant.owner_user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Access grant not found",
        )
    grant.is_revoked = True
    db.commit()
    db.refresh(grant)
    return grant
