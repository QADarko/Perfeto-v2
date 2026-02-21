# Production / live beta checklist

Before putting Perfeto on the internet, ensure the following.

## 1. Environment

- **PERFETO_ENV=production**  
  Disables default admin seed and enables first-admin setup flow. Login/register are blocked until the first admin is created via the setup form on the login page.

- **PERFETO_SECRET_KEY**  
  Must be set when `PERFETO_ENV=production`. Use a long random value (e.g. 32+ chars). The app refuses to start in production with the default secret.

- **PERFETO_CORS_ORIGINS**  
  Comma-separated list of allowed frontend origins (e.g. `https://app.perfeto.example.com`). In production the app logs a warning if origins still contain `localhost` or `127.0.0.1`.

- **HTTPS**  
  Run the API behind a reverse proxy or platform that terminates TLS (e.g. Cloudflare, nginx, or your host’s TLS). The backend does not serve TLS itself.

## 2. First admin (production only)

When there are no users:

1. Open the login page. The UI shows **First-time setup**.
2. Enter email and password and click **Create admin**.
3. After success, sign in with those credentials.

Registration and normal login are disabled until the first admin exists.

## 3. Run throttling and quotas

- **Per user:** 30 runs per hour (configurable via `PERFETO_RUNS_PER_HOUR`).
- **Per IP:** 30 runs per hour (same window).
- **Concurrency:** Max 1 active run per user at a time.
- **Daily quota:** 50 runs per user per 24h (configurable via `PERFETO_RUNS_DAILY_QUOTA`).

When a limit is hit, `/api/run` returns **429** with a clear message.

## 4. API keys (CI integrations)

- **Create:** `POST /api/me/keys` with optional `{ "name": "CI" }`. Returns `{ "id", "name", "key", "created_at" }`. The **key** (e.g. `perfeto_xxx`) is shown only once; store it as a secret.
- **Auth:** Use `Authorization: Bearer <api_key>` instead of a JWT. The same token can be used for all API calls (run, reports, etc.).
- **List:** `GET /api/me/keys` returns `{ "id", "name", "created_at" }` (keys masked).
- **Revoke:** `DELETE /api/me/keys/{id}`.

## 5. Domain allowlist (load testing)

When **PERFETO_ALLOWED_LOAD_DOMAINS** is set (comma-separated hostnames), load and security runs may only target URLs whose host is in that list. Example:

```bash
PERFETO_ALLOWED_LOAD_DOMAINS=api.example.com,staging.example.com
```

If a collection or single run uses any other host, `/api/run` returns **400** with a message to add the host or contact the administrator. Leave unset to allow all hosts (default).

**Async runs:** Runs are currently synchronous. The database supports run **state** (`queued` / `running` / `completed` / `failed`) and **GET /api/runs/{run_id}** returns status for polling; a queue/worker can be added later for long-running jobs.

## 5.1. Scheduler (scheduled runs)

- **PERFETO_SCHEDULER_INTERVAL_SEC** (default `60`) – How often the scheduler checks for due schedules (seconds). See [SCHEDULER.md](SCHEDULER.md) for idempotency, source=`scheduled`, and missed-runs (skip, no catch-up) behavior.

## 6. Operational essentials

- **Logs**  
  Run start and end are logged (user, workspace, mode, target, duration). Ensure your process manager or platform captures stdout/stderr.

- **Backups**  
  Back up the `.perfeto` volume (or equivalent): it contains SQLite `perfeto.db` and all user data (workspaces, reports). Schedule regular backups if you care about retention.

- **Health**  
  Use `GET /api/health` for liveness/readiness. Docker Compose already uses `restart: unless-stopped`; point your orchestrator at the health URL if needed.

## 7. Suggested live beta setup

- **Backend:** Docker Compose on a VPS, or Render/Fly/Railway, with `PERFETO_ENV=production` and the env vars above.
- **Frontend:** Static build (e.g. Vite) deployed to Vercel/Netlify, with `VITE_API_URL` pointing at your API.
- **TLS:** Cloudflare or platform TLS in front of the API.
- **Access:** Consider invite-only signup or quotas until you’re ready for broader use.
