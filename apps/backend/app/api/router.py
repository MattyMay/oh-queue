from fastapi import APIRouter, Depends

from app.api.origins import refuse_cross_origin_writes
from app.api.routes import (
    auth,
    calendars,
    courses,
    entries,
    health,
    queues,
    schedules,
    users,
)

# Aggregate all route modules under a single router.
# Add new feature routers here as the app grows.
api_router = APIRouter(dependencies=[Depends(refuse_cross_origin_writes)])
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(courses.router)
api_router.include_router(queues.router)
api_router.include_router(entries.router)
api_router.include_router(schedules.router)
api_router.include_router(calendars.router)
api_router.include_router(users.router)
