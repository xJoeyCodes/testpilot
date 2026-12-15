from fastapi import APIRouter

from backend.app.schemas.service import HealthStatus

router = APIRouter(prefix="/api/v1", tags=["health"])


@router.get("/health")
async def health() -> HealthStatus:
    return HealthStatus()
