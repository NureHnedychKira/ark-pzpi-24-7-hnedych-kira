"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    """Immutable runtime settings for the PulseLog server."""

    app_name: str = "PulseLog Health Monitoring API"
    app_version: str = "1.0.0"
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./pulselog.db")
    jwt_secret_key: str = os.getenv(
        "JWT_SECRET_KEY",
        "pulselog-dev-secret-change-in-production",
    )
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = int(
        os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "120")
    )


settings = Settings()
