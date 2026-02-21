# Architecture

This repository follows a platform-style structure with clear top-level ownership.

## Top-level responsibilities

- `backend/`: API service (FastAPI)
- `src/`, `public/`: frontend app (Vite + React)
- `perfeto/`: core execution engine (shared by CLI and backend)
- `compose/`, `docker-compose.yml`, `Dockerfile`: deployment and runtime infrastructure
- `docs/`: setup, Docker, CI, and architecture documentation

## Backend structure (best-practice baseline)

- `backend/main.py`: ASGI entrypoint + app factory (`create_app`)
- `backend/app.py`: legacy API implementation (existing business routes)
- `backend/api/router.py`: top-level router composition
- `backend/api/routes/`: modular route files (`auth.py`, `health.py`, `workspaces.py`, `integrations.py`)
- `backend/api/deps/`: shared API dependencies (auth token extraction, current user)
- `backend/api/schemas/`: API request/response models per domain (`auth.py`, `workspaces.py`, `integrations.py`)
- `backend/services/`: service layer for reusable domain logic (`integrations.py`)
- `backend/auth.py`, `backend/db.py`, `backend/workspaces.py`: domain services
- `backend/tests/`: backend tests

## Principles

- Keep entrypoint thin and stable (`backend/main.py`).
- Add all new endpoints in `backend/api/routes/*` and include through `backend/api/router.py`.
- Move business logic out of route handlers into domain modules over time.
- Keep frontend, backend, and core engine boundaries explicit at the repository root.

## Migration path

1. Keep existing routes in `backend/app.py` stable while extracting one domain at a time.
2. For each extracted domain, move:
   - request/response models to `backend/api/schemas/<domain>.py`
   - auth/common dependencies to `backend/api/deps/*`
   - route handlers to `backend/api/routes/<domain>.py`
3. Include the new router in `backend/api/router.py`.
4. Remove duplicated route handlers from `backend/app.py` only after route parity is verified.
