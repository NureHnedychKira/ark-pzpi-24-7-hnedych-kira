"""Business logic endpoints: aggregates, trend analysis, summaries, i18n, GDPR."""

from __future__ import annotations

from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.schemas import DailyAggregateResponse
from app.security import get_current_user
from app.services.admin import export_user_gdpr_package
from app.services.analytics import (
    build_diary_summary,
    compute_user_trends,
    recompute_daily_aggregate,
)
from app.services.i18n import (
    convert_distance,
    convert_temperature,
    format_local_datetime,
    translate,
)

router = APIRouter(prefix="/api/v1/analytics", tags=["Business Logic & Analytics"])


@router.post("/recompute", response_model=DailyAggregateResponse)
def recompute_day(
    target_date: date = Query(..., description="UTC date (YYYY-MM-DD) to aggregate"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Recompute daily physiological aggregate and missed-window count."""
    return recompute_daily_aggregate(db, current_user.id, target_date)


@router.get("/trends")
def get_trends(
    window_days: int = Query(default=14, ge=3, le=90),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Compute personal rolling baseline and z-score deviation."""
    return compute_user_trends(db, current_user, window_days=window_days)


@router.get("/summary")
def get_diary_summary(
    start_date: date = Query(...),
    end_date: date = Query(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Generate an explainable non-diagnostic diary summary for a date range."""
    return build_diary_summary(db, current_user, start_date, end_date)


@router.get("/i18n/preview")
def preview_localization(
    distance_km: float = Query(default=5.0, ge=0.0),
    temp_celsius: float = Query(default=36.6),
    current_user: User = Depends(get_current_user),
) -> dict[str, object]:
    """Demonstrate timezone, locale, and measurement unit conversion for current user."""
    now_utc = datetime.now(timezone.utc)
    dist_val, dist_unit = convert_distance(distance_km, current_user.unit_system)
    temp_val, temp_unit = convert_temperature(temp_celsius, current_user.unit_system)
    return {
        "locale": current_user.locale,
        "timezone": current_user.timezone_name,
        "unit_system": current_user.unit_system,
        "utc_time": now_utc.isoformat(),
        "local_time": format_local_datetime(
            now_utc,
            current_user.timezone_name,
            current_user.locale,
        ),
        "distance": {"value": dist_val, "unit": dist_unit},
        "temperature": {"value": temp_val, "unit": temp_unit},
        "disclaimer": translate("disclaimer", current_user.locale),
    }


@router.get("/gdpr/export")
def export_my_gdpr_data(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Export all personal data of the authenticated user (GDPR portability)."""
    return export_user_gdpr_package(db, current_user)
