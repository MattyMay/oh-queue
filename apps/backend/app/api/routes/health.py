from fastapi import APIRouter

from app.api.deps import Health
from app.schemas.health import DatabaseHealthPublic, HealthPublic

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> HealthPublic:
    """Liveness probe — the app is up."""
    return HealthPublic(status="ok")


@router.get("/health/db")
async def health_db(checks: Health) -> DatabaseHealthPublic:
    """Readiness probe — the app can reach the database."""
    await checks.ping_database()
    return DatabaseHealthPublic(status="ok", database="connected")
