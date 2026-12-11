"""Internationalization (UK/EN), timezone conversion, and unit formatting."""

from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

MESSAGES: dict[str, dict[str, str]] = {
    "uk": {
        "disclaimer": (
            "Примітка: навчальний прототип PulseLog призначений лише для "
            "самоспостереження та не встановлює медичних діагнозів."
        ),
        "trend_normal": "Показники пульсу перебувають у межах індивідуальної норми.",
        "trend_elevated": "Зафіксовано підвищення середнього пульсу відносно 14-денної базової лінії.",
        "trend_lowered": "Зафіксовано зниження середнього пульсу відносно 14-денної базової лінії.",
        "trend_insufficient": "Недостатньо історичних даних для обчислення індивідуального тренду.",
        "summary_header": "Підсумок щоденника за період {start} .. {end}",
        "summary_sessions": "Оброблено сеансів: {count} (посилання на ID: {ids}).",
        "summary_gaps": "Виявлено пропущених часових вікон: {gaps}.",
        "summary_wellbeing": "Середня оцінка самопочуття: {mood}/5, середній сон: {sleep} год.",
    },
    "en": {
        "disclaimer": (
            "Note: the PulseLog educational prototype is intended for personal "
            "tracking only and does not provide medical diagnoses."
        ),
        "trend_normal": "Heart rate metrics remain within the personal baseline range.",
        "trend_elevated": "Average heart rate is elevated relative to the 14-day personal baseline.",
        "trend_lowered": "Average heart rate is lower than the 14-day personal baseline.",
        "trend_insufficient": "Insufficient historical records to compute a personal trend.",
        "summary_header": "Diary summary for period {start} .. {end}",
        "summary_sessions": "Processed sessions: {count} (session IDs: {ids}).",
        "summary_gaps": "Detected missed measurement windows: {gaps}.",
        "summary_wellbeing": "Average mood score: {mood}/5, average sleep: {sleep} h.",
    },
}


def translate(key: str, locale: str = "uk", **kwargs: object) -> str:
    """Return a localized message string formatted with keyword parameters."""
    lang = locale if locale in MESSAGES else "uk"
    template = MESSAGES[lang].get(key, MESSAGES["en"].get(key, key))
    return template.format(**kwargs)


def format_local_datetime(dt: datetime, timezone_name: str, locale: str = "uk") -> str:
    """Convert a UTC datetime into the user's local timezone and locale format."""
    aware = dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    try:
        tz = ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError:
        tz = timezone.utc
    local_dt = aware.astimezone(tz)
    if locale == "en":
        return local_dt.strftime("%Y-%m-%d %I:%M %p %Z")
    return local_dt.strftime("%d.%m.%Y %H:%M %Z")


def convert_distance(km: float, unit_system: str = "metric") -> tuple[float, str]:
    """Convert kilometers into metric (km) or imperial (mi) units."""
    if unit_system == "imperial":
        return round(km * 0.621371, 2), "mi"
    return round(km, 2), "km"


def convert_temperature(celsius: float, unit_system: str = "metric") -> tuple[float, str]:
    """Convert Celsius temperature into metric (C) or imperial (F) units."""
    if unit_system == "imperial":
        return round(celsius * 9.0 / 5.0 + 32.0, 1), "F"
    return round(celsius, 1), "C"
