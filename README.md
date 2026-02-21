# Perfeto v2

API Runtime Intelligence Platform.

## Project layout

| Path | Purpose |
|------|---------|
| **`backend/`** | **FastAPI server** (`app.py`): auth, workspaces, collections, **POST /api/run**, **GET /api/reports**, import. |
| `backend/auth.py` | JWT, bcrypt, rate limiting. |
| `backend/db.py` | SQLite: users, workspaces, runs. |
| `backend/workspaces.py` | Per-user workspace isolation and paths. |
| `perfeto/` | Core engine (CLI + library): HTTP runs, load, security, reporting. |
| `perfeto.py` | CLI entrypoint; web UI uses the same engine via the backend API. |
| `src/` | Vite + React frontend. |
| `docs/ARCHITECTURE.md` | Top-level platform structure and backend module conventions. |

## Run the app

Full local setup steps are in **[docs/DEVELOPMENT.md](docs/DEVELOPMENT.md)**.
Architecture guide is in **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)**.

**Terminal 1 - backend (port 8000)**

```bash
npm run dev:backend
```

**Terminal 2 - frontend (port 5173)**

```bash
npm run dev
```

Then open **http://localhost:5173** and sign in.

**Default admin:** `admin@perfeto.local` / `Admin123!`

If login hangs or shows `Cannot reach server`, ensure the backend is running on port 8000.

## Security (internal data)

- **Authentication:** Passwords are hashed with bcrypt; JWT access tokens (short-lived). Rate limiting on login/register.
- **Workspace isolation:** Each user can access only their own workspaces; workspace IDs are validated on every request.
- **Path traversal:** Report IDs and collection/group names are validated to prevent path traversal and injection.
- **Production:** Copy `.env.example` to `.env`, set `PERFETO_ENV=production` and a strong `PERFETO_SECRET_KEY`. Change the default admin password after first login.

## Docker (production)

```bash
docker compose up -d
```

- **API:** port 8000 (or set `PORT`).
- **Frontend:** build with `npm run build` and serve `dist/` with any static host, or mount it in the same stack (see `docker-compose.yml`).

See **[docs/DOCKER.md](docs/DOCKER.md)** for quick start and multi-node presets (`compose/quickstart.yml`, `compose/multi-node-load.yml`).

## CI/CD

Copy-paste examples for **GitHub Actions**, **GitLab CI**, and **Azure DevOps** are in **[docs/ci/](docs/ci/)**. They use `POST /api/run` and fail the job when the run fails.

API docs when running: http://localhost:8000/docs
