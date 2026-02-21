"""Health and readiness endpoints."""
from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get("/healthz")
def healthz() -> dict[str, str]:
    """Basic liveness probe for uptime checks."""
    return {"status": "ok"}


@router.get("/readyz")
def readyz() -> dict[str, str]:
    """Basic readiness probe for orchestration systems."""
    return {"status": "ready"}

