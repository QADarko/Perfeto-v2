"""ASGI entrypoint and application factory for the backend API."""
from fastapi import FastAPI

from backend.api.router import api_router
from backend.app import app as legacy_app


def _route_exists(app: FastAPI, path: str) -> bool:
    for route in app.router.routes:
        if getattr(route, "path", None) == path:
            return True
    return False


def create_app() -> FastAPI:
    """Create the API app with modular top-level routers."""
    if not _route_exists(legacy_app, "/healthz"):
        legacy_app.include_router(api_router)
    return legacy_app


app = create_app()

__all__ = ["app", "create_app"]
