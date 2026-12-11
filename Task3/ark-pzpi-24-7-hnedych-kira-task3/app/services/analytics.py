"""Mathematical business logic for PulseLog wearable health monitoring."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    DailyAggregate,
    MeasurementSession,
    SensorReading,
    User,
    WellbeingEntry,
)
from app.services.i18n import translate

GRAVITY_G = 1.0
MOTION_ARTIFACT_THRESHOLD_G = 0.85
MIN_VALID_SQI = 0.65
MIN_PHYSIOLOGICAL_BPM = 38.0
MAX_PHYSIOLOGICAL_BPM = 210.0
EXPECTED_DAILY_WINDOWS = 4


@dataclass(frozen=True)
class ReadingQualityResult:
    """Evaluated signal quality index and artifact decision for one reading."""

    accel_magnitude: float
    motion_delta: float
    computed_sqi: float
    is_artifact: bool


def evaluate_reading_quality(
    bpm: float,
    ppg_raw: float,
    accel_x: float,
    accel_y: float,
    accel_z: float,
    reported_sqi: float,
    reported_artifact: bool,
) -> ReadingQualityResult:
    """Compute IMU motion magnitude, adjusted SQI, and artifact flag.

    Motion artifacts are detected when dynamic acceleration deviates sharply
    from 1g gravity or when heart rate leaves physiological bounds.
    """
    magnitude = math.sqrt(accel_x**2 + accel_y**2 + accel_z**2)
    motion_delta = abs(magnitude - GRAVITY_G)

    # Penalize SQI proportionally to excess sensor motion
    motion_penalty = min(0.6, max(0.0, (motion_delta - 0.25) * 0.65))
    ppg_penalty = 0.25 if (ppg_raw <= 10.0 or ppg_raw >= 1020.0) else 0.0
    computed_sqi = round(max(0.0, min(1.0, reported_sqi - motion_penalty - ppg_penalty)), 3)

    out_of_bounds = bpm < MIN_PHYSIOLOGICAL_BPM or bpm > MAX_PHYSIOLOGICAL_BPM
    excessive_motion = motion_delta > MOTION_ARTIFACT_THRESHOLD_G
    is_artifact = bool(
        reported_artifact
        or out_of_bounds
        or excessive_motion
        or computed_sqi < MIN_VALID_SQI
    )
    return ReadingQualityResult(
        accel_magnitude=round(magnitude, 3),
        motion_delta=round(motion_delta, 3),
        computed_sqi=computed_sqi,
        is_artifact=is_artifact,
    )


def _percentile(sorted_values: list[float], p: float) -> float:
    """Compute linear-interpolated percentile p in [0, 100] on sorted values."""
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return sorted_values[0]
    rank = (p / 100.0) * (len(sorted_values) - 1)
    low = int(math.floor(rank))
    high = int(math.ceil(rank))
    if low == high:
        return sorted_values[low]
    weight = rank - low
    return sorted_values[low] * (1.0 - weight) + sorted_values[high] * weight


def recompute_daily_aggregate(
    db: Session,
    user_id: int,
    target_date: date,
) -> DailyAggregate:
    """Aggregate valid sensor readings and sessions for a single UTC date."""
    day_start = datetime.combine(target_date, datetime.min.time(), tzinfo=timezone.utc)
    day_end = day_start + timedelta(days=1)

    sessions = list(
        db.scalars(
            select(MeasurementSession).where(
                MeasurementSession.user_id == user_id,
                MeasurementSession.started_at >= day_start,
                MeasurementSession.started_at < day_end,
            )
        ).all()
    )
    session_ids = [s.id for s in sessions]

    valid_readings: list[SensorReading] = []
    if session_ids:
        valid_readings = list(
            db.scalars(
                select(SensorReading).where(
                    SensorReading.session_id.in_(session_ids),
                    SensorReading.is_artifact.is_(False),
                )
            ).all()
        )

    valid_bpms = sorted(r.bpm for r in valid_readings)
    avg_bpm = round(sum(valid_bpms) / len(valid_bpms), 2) if valid_bpms else None
    resting_bpm = round(_percentile(valid_bpms, 10.0), 2) if valid_bpms else None

    if valid_readings:
        deltas = [
            abs(math.sqrt(r.accel_x**2 + r.accel_y**2 + r.accel_z**2) - GRAVITY_G)
            for r in valid_readings
        ]
        activity_index = round(min(100.0, (sum(deltas) / len(deltas)) * 100.0), 2)
    else:
        activity_index = 0.0

    valid_sessions_count = sum(1 for s in sessions if s.quality_flag != "low_quality")
    missed_windows = max(0, EXPECTED_DAILY_WINDOWS - len(sessions))

    existing = db.scalar(
        select(DailyAggregate).where(
            DailyAggregate.user_id == user_id,
            DailyAggregate.aggregate_date == target_date,
        )
    )
    if existing is None:
        existing = DailyAggregate(
            user_id=user_id,
            aggregate_date=target_date,
        )
        db.add(existing)

    existing.resting_bpm = resting_bpm
    existing.avg_bpm = avg_bpm
    existing.activity_index = activity_index
    existing.valid_sessions_count = valid_sessions_count
    existing.missed_windows_count = missed_windows
    existing.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(existing)
    return existing


def compute_user_trends(
    db: Session,
    user: User,
    window_days: int = 14,
) -> dict[str, object]:
    """Calculate rolling baseline mean, standard deviation, and latest z-score."""
    since_date = date.today() - timedelta(days=window_days)
    aggregates = list(
        db.scalars(
            select(DailyAggregate)
            .where(
                DailyAggregate.user_id == user.id,
                DailyAggregate.aggregate_date >= since_date,
                DailyAggregate.avg_bpm.is_not(None),
            )
            .order_by(DailyAggregate.aggregate_date.asc())
        ).all()
    )

    if len(aggregates) < 2:
        return {
            "window_days": window_days,
            "days_analyzed": len(aggregates),
            "baseline_mean_bpm": aggregates[0].avg_bpm if aggregates else None,
            "baseline_std_bpm": 0.0,
            "latest_bpm": aggregates[-1].avg_bpm if aggregates else None,
            "z_score": 0.0,
            "status": "insufficient_data",
            "message": translate("trend_insufficient", user.locale),
            "disclaimer": translate("disclaimer", user.locale),
        }

    values = [float(a.avg_bpm) for a in aggregates if a.avg_bpm is not None]
    baseline_values = values[:-1]
    latest_bpm = values[-1]

    mean_bpm = sum(baseline_values) / len(baseline_values)
    variance = sum((v - mean_bpm) ** 2 for v in baseline_values) / len(baseline_values)
    std_bpm = math.sqrt(variance)
    z_score = (latest_bpm - mean_bpm) / std_bpm if std_bpm > 1e-6 else 0.0

    if z_score >= 1.5:
        status_key = "elevated"
        msg_key = "trend_elevated"
    elif z_score <= -1.5:
        status_key = "lowered"
        msg_key = "trend_lowered"
    else:
        status_key = "normal"
        msg_key = "trend_normal"

    return {
        "window_days": window_days,
        "days_analyzed": len(values),
        "baseline_mean_bpm": round(mean_bpm, 2),
        "baseline_std_bpm": round(std_bpm, 2),
        "latest_bpm": round(latest_bpm, 2),
        "z_score": round(z_score, 3),
        "status": status_key,
        "message": translate(msg_key, user.locale),
        "disclaimer": translate("disclaimer", user.locale),
    }


def build_diary_summary(
    db: Session,
    user: User,
    start_date: date,
    end_date: date,
) -> dict[str, object]:
    """Generate an explainable non-diagnostic diary summary with session refs."""
    start_dt = datetime.combine(start_date, datetime.min.time(), tzinfo=timezone.utc)
    end_dt = datetime.combine(end_date + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc)

    sessions = list(
        db.scalars(
            select(MeasurementSession)
            .where(
                MeasurementSession.user_id == user.id,
                MeasurementSession.started_at >= start_dt,
                MeasurementSession.started_at < end_dt,
            )
            .order_by(MeasurementSession.started_at.asc())
        ).all()
    )
    wellbeing = list(
        db.scalars(
            select(WellbeingEntry)
            .where(
                WellbeingEntry.user_id == user.id,
                WellbeingEntry.entry_date >= start_date,
                WellbeingEntry.entry_date <= end_date,
            )
            .order_by(WellbeingEntry.entry_date.asc())
        ).all()
    )
    aggregates = list(
        db.scalars(
            select(DailyAggregate).where(
                DailyAggregate.user_id == user.id,
                DailyAggregate.aggregate_date >= start_date,
                DailyAggregate.aggregate_date <= end_date,
            )
        ).all()
    )

    session_ids = [s.id for s in sessions]
    total_gaps = sum(a.missed_windows_count for a in aggregates)
    avg_mood = (
        round(sum(w.mood_score for w in wellbeing) / len(wellbeing), 2)
        if wellbeing
        else 0.0
    )
    avg_sleep = (
        round(sum(w.sleep_hours for w in wellbeing) / len(wellbeing), 2)
        if wellbeing
        else 0.0
    )

    lines = [
        translate("summary_header", user.locale, start=start_date.isoformat(), end=end_date.isoformat()),
        translate(
            "summary_sessions",
            user.locale,
            count=len(sessions),
            ids=", ".join(f"#{sid}" for sid in session_ids) if session_ids else "none",
        ),
        translate("summary_gaps", user.locale, gaps=total_gaps),
        translate("summary_wellbeing", user.locale, mood=avg_mood, sleep=avg_sleep),
        translate("disclaimer", user.locale),
    ]

    return {
        "period_start": start_date.isoformat(),
        "period_end": end_date.isoformat(),
        "referenced_session_ids": session_ids,
        "missed_windows_total": total_gaps,
        "wellbeing_entries_count": len(wellbeing),
        "summary_text": " ".join(lines),
        "generator": "deterministic_fallback",
    }
