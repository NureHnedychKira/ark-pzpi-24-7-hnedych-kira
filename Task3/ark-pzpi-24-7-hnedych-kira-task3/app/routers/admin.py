"""Administrative endpoints protected by role-based access control (RBAC)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AuditLog, User
from app.schemas import UserResponse
from app.security import require_admin
from app.services.admin import (
    create_database_backup,
    export_aggregates_csv,
    import_system_settings_and_aggregates,
    list_certificates,
    record_audit_event,
    rotate_certificate,
)

router = APIRouter(prefix="/api/v1/admin", tags=["System Administration"])


class AdminUserUpdateRequest(BaseModel):
    role: str | None = Field(default=None, pattern="^(user|admin)$")
    is_active: bool | None = None


class ImportAggregatesRequest(BaseModel):
    records: list[dict[str, object]] = Field(min_length=1)


class CertificateRotateRequest(BaseModel):
    alias: str = Field(min_length=2, max_length=64)
    common_name: str = Field(min_length=3, max_length=128)
    issuer: str = Field(default="PulseLog Internal CA", max_length=128)
    validity_days: int = Field(default=365, ge=30, le=825)


@router.get("/users", response_model=list[UserResponse])
def admin_list_users(
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[User]:
    """List all registered user accounts."""
    return list(db.scalars(select(User).order_by(User.id.asc())).all())


@router.patch("/users/{user_id}", response_model=UserResponse)
def admin_update_user(
    user_id: int,
    payload: AdminUserUpdateRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> User:
    """Update a user's role or activation state and write an audit log entry."""
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(target, field, value)
    db.commit()
    db.refresh(target)

    record_audit_event(
        db,
        user_id=admin.id,
        action="admin.user.update",
        entity_type="user",
        entity_id=str(target.id),
        details=str(updates),
    )
    return target


@router.get("/audit-logs")
def admin_list_audit_logs(
    limit: int = 50,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[dict[str, object]]:
    """Return recent security and administrative audit events."""
    logs = list(
        db.scalars(
            select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)
        ).all()
    )
    return [
        {
            "id": log.id,
            "user_id": log.user_id,
            "action": log.action,
            "entity_type": log.entity_type,
            "entity_id": log.entity_id,
            "details": log.details,
            "created_at": log.created_at.isoformat(),
        }
        for log in logs
    ]


@router.post("/backup")
def admin_create_backup(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Generate a SHA-256 checksummed JSON backup of database records."""
    return create_database_backup(db, admin_user_id=admin.id)


@router.get("/export/csv")
def admin_export_csv(
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Response:
    """Export daily aggregates as UTF-8 CSV."""
    csv_body = export_aggregates_csv(db)
    return Response(
        content=csv_body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=daily_aggregates.csv"},
    )


@router.post("/import")
def admin_import_aggregates(
    payload: ImportAggregatesRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    """Import daily aggregates from a JSON payload."""
    count = import_system_settings_and_aggregates(
        db,
        admin_user_id=admin.id,
        records=payload.records,
    )
    return {"imported_records": count}


@router.get("/certificates")
def admin_list_certificates(
    _admin: User = Depends(require_admin),
) -> list[dict[str, str]]:
    """List registered TLS certificates and validity metadata."""
    return list_certificates()


@router.post("/certificates/rotate")
def admin_rotate_certificate(
    payload: CertificateRotateRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Register or rotate a TLS certificate metadata entry."""
    return rotate_certificate(
        db,
        admin_user_id=admin.id,
        alias=payload.alias,
        common_name=payload.common_name,
        issuer=payload.issuer,
        validity_days=payload.validity_days,
    )
