"""FastAPI application entry point for the PulseLog backend."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import settings
from app.database import Base, engine
from app.routers import (
    access,
    admin,
    analytics,
    auth,
    consents,
    devices,
    sessions,
    wellbeing,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Ensure database tables exist on application startup."""
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "REST API for the PulseLog wearable health monitoring prototype. "
        "Note: this educational prototype does not provide medical diagnoses."
    ),
    lifespan=lifespan,
)

app.include_router(auth.router)
app.include_router(consents.router)
app.include_router(devices.router)
app.include_router(sessions.router)
app.include_router(wellbeing.router)
app.include_router(access.router)
app.include_router(analytics.router)
app.include_router(admin.router)


@app.get("/health", tags=["System"])
def health_check() -> dict[str, str]:
    """Liveness probe endpoint."""
    return {"status": "ok", "service": settings.app_name}
