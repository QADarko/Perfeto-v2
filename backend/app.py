from __future__ import annotations

import datetime
import json
import logging
import os
import re
import threading
import time
import urllib.parse
from typing import Any, Dict, List, Literal, Optional

from fastapi import Body, Depends, FastAPI, HTTPException, UploadFile, File, Request, Response, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel, Field, HttpUrl

import copy
import dataclasses
import perfeto

from backend import alerts, auth, db as backend_db, metrics_export, workspaces

logger = logging.getLogger(__name__)

# Run throttle: per-user and per-IP hourly limit, per-user daily quota, max 1 concurrent per user
_RUNS_PER_HOUR = int(os.environ.get("PERFETO_RUNS_PER_HOUR", "30").strip()) if os.environ.get("PERFETO_RUNS_PER_HOUR", "30").strip().isdigit() else 30
_RUNS_DAILY_QUOTA = int(os.environ.get("PERFETO_RUNS_DAILY_QUOTA", "50").strip()) if os.environ.get("PERFETO_RUNS_DAILY_QUOTA", "50").strip().isdigit() else 50
_run_throttle: List[tuple[str, str, float]] = []  # (email, ip, ts)
_run_throttle_lock = threading.Lock()
_active_runs: set = set()  # emails currently inside run_tests


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _check_run_limits(request: Request, email: str) -> None:
    """Raise 429 if user or IP over hourly limit, or user over daily quota, or user already has an active run."""
    with _run_throttle_lock:
        if email in _active_runs:
            raise HTTPException(status_code=429, detail="You already have a run in progress. Wait for it to finish.")
        now = time.time()
        hour_ago = now - 3600
        recent = [(e, i, t) for e, i, t in _run_throttle if t > hour_ago]
        user_count = sum(1 for e, _, _ in recent if e == email)
        ip = _client_ip(request)
        ip_count = sum(1 for _, i, _ in recent if i == ip)
        if user_count >= _RUNS_PER_HOUR:
            raise HTTPException(status_code=429, detail=f"Run limit: max {_RUNS_PER_HOUR} runs per hour. Try again later.")
        if ip_count >= _RUNS_PER_HOUR:
            raise HTTPException(status_code=429, detail=f"Run limit: max {_RUNS_PER_HOUR} runs per hour for this IP. Try again later.")
    since_24h = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%S")
    daily = backend_db.run_count_since(email, since_24h)
    if daily >= _RUNS_DAILY_QUOTA:
        raise HTTPException(status_code=429, detail=f"Daily run quota ({_RUNS_DAILY_QUOTA}) reached. Resets in 24 hours.")


def _record_run_start(request: Request, email: str) -> None:
    with _run_throttle_lock:
        _active_runs.add(email)
        _run_throttle.append((email, _client_ip(request), time.time()))
        # keep throttle list bounded (e.g. last 2h of entries)
        cutoff = time.time() - 7200
        while _run_throttle and _run_throttle[0][2] < cutoff:
            _run_throttle.pop(0)


def _record_run_end(email: str) -> None:
    with _run_throttle_lock:
        _active_runs.discard(email)

# Safe report id: alphanumeric, underscore, hyphen only (no path traversal)
REPORT_ID_PATTERN = re.compile(r"^[a-zA-Z0-9_.-]+$")
# Group/name_path: no ".." or absolute path segments
UNSAFE_PATH_RE = re.compile(r"\.\.|/\.\.|\\\\|[\x00-\x1f]")

# Domain allowlist for load/security testing (when set, only these hosts may be targeted)
_ALLOWED_LOAD_DOMAINS: Optional[List[str]] = None


# Common public hosts often used for API testing (allowed in dev when allowlist is set)
_DEV_ALLOWED_LOAD_HOSTS = [
    "jsonplaceholder.typicode.com",
    "httpbin.org",
    "api.example.com",
]


def _get_allowed_load_domains() -> Optional[List[str]]:
    """None = allow all (env not set). Non-empty list = only these hosts allowed."""
    global _ALLOWED_LOAD_DOMAINS
    if _ALLOWED_LOAD_DOMAINS is not None:
        return _ALLOWED_LOAD_DOMAINS or None  # [] is the "env not set" sentinel
    raw = os.environ.get("PERFETO_ALLOWED_LOAD_DOMAINS", "").strip()
    if not raw:
        _ALLOWED_LOAD_DOMAINS = []  # sentinel: env not set, allow all
        return None
    _ALLOWED_LOAD_DOMAINS = [d.strip().lower() for d in raw.split(",") if d.strip()]
    if not _ALLOWED_LOAD_DOMAINS:
        return None
    # Always merge common dev/demo hosts so jsonplaceholder, httpbin etc. work without extra config
    merged = set(_ALLOWED_LOAD_DOMAINS)
    for h in _DEV_ALLOWED_LOAD_HOSTS:
        merged.add(h.lower())
    _ALLOWED_LOAD_DOMAINS = list(merged)
    return _ALLOWED_LOAD_DOMAINS


def _host_from_url(url: str) -> str:
    try:
        from urllib.parse import urlparse
        p = urlparse(url if isinstance(url, str) else str(url))
        host = (p.hostname or p.netloc or "").strip().lower()
        return host
    except Exception:
        return ""


def _validate_load_domains(urls: List[str]) -> None:
    """Raise 400 if PERFETO_ALLOWED_LOAD_DOMAINS is set and any URL's host is not in the list."""
    allowed = _get_allowed_load_domains()
    if allowed is None:
        return
    for u in urls:
        host = _host_from_url(u)
        if not host:
            continue
        if host not in allowed:
            raise HTTPException(
                status_code=400,
                detail=f"Load testing is restricted to allowed domains. Host '{host}' is not in PERFETO_ALLOWED_LOAD_DOMAINS. Add it or contact the administrator.",
            )

# Configurable caps (env overrides; applied at runtime)
def _cap_vus() -> int:
    v = os.environ.get("PERFETO_MAX_VUS", "").strip()
    return int(v) if v.isdigit() else perfeto.MAX_VUS_CAP

def _cap_duration() -> int:
    v = os.environ.get("PERFETO_MAX_DURATION", "600").strip()
    return int(v) if v.isdigit() else 600

def _cap_timeout() -> int:
    v = os.environ.get("PERFETO_MAX_TIMEOUT", "300").strip()
    return int(v) if v.isdigit() else 300


class RunRequest(BaseModel):
    scope: Literal["collection", "single"]
    mode: Literal[
        "api",
        "load",
        "security",
        "api+load",
        "api+security",
        "load+security",
        "api+load+security",
    ] = "api"
    workspace_id: Optional[str] = None
    environment: Optional[str] = None
    collection_name: Optional[str] = Field(None, max_length=256)
    url: Optional[HttpUrl] = None
    method: Optional[str] = None
    headers: Optional[Dict[str, str]] = None  # scope="single" only
    body: Optional[str] = Field(None, max_length=512_000)  # scope="single" only; set Content-Type in headers
    timeout: int = Field(perfeto.DEFAULT_TIMEOUT_S, ge=1, le=300)  # 1–300 s
    vus: Optional[int] = Field(None, ge=1, le=perfeto.MAX_VUS_CAP)
    duration: Optional[int] = Field(None, ge=1, le=600)  # 1–600 s (10 min cap)
    ramp_up_s: Optional[int] = Field(None, ge=0)
    stages: Optional[List[Dict[str, Any]]] = None  # scenario DSL: executor, warmup_s, duration_s, graceful_stop_s, target_rps, etc.
    think_time_ms: Optional[int] = Field(None, ge=0)
    think_time_min_ms: Optional[int] = Field(None, ge=0)
    think_time_max_ms: Optional[int] = Field(None, ge=0)
    weights: Optional[List[int]] = None  # per-request weights (same length as requests)
    auto_fail_on_threshold: bool = False
    thresholds: Optional[Dict[str, Any]] = None  # p95_ms_max, p99_ms_max, avg_ms_max, error_rate_pct_max, rps_min, per_endpoint[]
    sla_p95_ms_max: Optional[int] = None
    sla_error_pct_max: Optional[float] = None
    stress_mode: bool = False
    stress_error_rate_pct: Optional[float] = Field(None, ge=0, le=100)  # stop when a step has more errors
    stress_step_vus: Optional[int] = Field(None, ge=1, le=perfeto.MAX_VUS_CAP)
    stress_step_duration_s: Optional[int] = Field(None, ge=1, le=600)
    stress_max_duration_s: Optional[int] = Field(None, ge=1, le=600)
    security_active_scan: bool = False
    security_injection_detection: bool = False
    security_parameter_fuzzing: bool = False
    security_dependency_cve_scan: bool = False
    security_tls_validation: bool = False
    security_include_writes: bool = False  # also send the extra checks with POST, PUT, PATCH and DELETE
    # When set, POST /api/run creates a schedule instead of running now (scope="collection" only)
    schedule_at: Optional[str] = Field(None, max_length=64)
    schedule_cron: Optional[str] = Field(None, max_length=128)
    schedule_timezone: str = Field("UTC", max_length=64)


class RunResponse(BaseModel):
    ui_status: Literal["passed", "failed", "warning"]
    payload: Dict[str, Any]
    run_id: Optional[str] = None  # for polling GET /api/runs/{run_id}
    passed: Optional[bool] = None  # true if run passed (for CLI/CI exit code: 0 when true, 1 when false)


class RequestSummary(BaseModel):
    name_path: str
    method: str
    url: str
    copied_from: Optional[str] = None  # name_path of the original, for requests in a collection built from others


class RequestDetail(BaseModel):
    """Full request for editing: name_path, method, url, headers, body."""
    name_path: str
    method: str
    url: str
    headers: Dict[str, str] = {}
    body: Optional[str] = None


class BuildCollectionRequest(BaseModel):
    """Put copies of existing requests in a new collection, or add them to an existing one."""
    name: str = Field(..., min_length=1, max_length=256)
    name_paths: List[str] = Field(..., min_length=1, max_length=5000)
    add_to_existing: bool = False


class CreateRequestRequest(BaseModel):
    """Create a new API request in a collection group."""
    group_name: str = Field(..., min_length=1, max_length=256)
    name: str = Field(..., min_length=1, max_length=256)
    method: str = "GET"
    url: str = Field("", max_length=8192)
    headers: Optional[Dict[str, str]] = None
    body: Optional[str] = Field(None, max_length=512_000)


class UpdateRequestRequest(BaseModel):
    """Update an existing request by name_path."""
    name_path: str = Field(..., min_length=1, max_length=512)
    method: Optional[str] = None
    url: Optional[str] = Field(None, max_length=8192)
    headers: Optional[Dict[str, str]] = None
    body: Optional[str] = Field(None, max_length=512_000)


class CollectionSummary(BaseModel):
    name: str
    requests: List[RequestSummary]


class ReportSummary(BaseModel):
    id: str
    filename: str
    type: str
    started_at: Optional[str]
    finished_at: Optional[str]
    primary_collection: Optional[str]
    status: Optional[str] = None  # "passed" | "failed" | "warning"
    parts: List[str] = []  # tests in a combined run: "api", "load", "security"


class TrendPoint(BaseModel):
    id: str
    filename: str
    type: str
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
    collection: Optional[str] = None
    status: Optional[str] = None
    metrics: Dict[str, Any] = Field(default_factory=dict)
    quality_gate: Optional[str] = None


class TrendRegression(BaseModel):
    id: str
    metric: str
    previous: Optional[float] = None
    current: Optional[float] = None
    delta: Optional[float] = None


class TrendSummary(BaseModel):
    total_points: int = 0
    regressions: int = 0
    avg_load_p95_ms: Optional[float] = None
    avg_load_rps: Optional[float] = None


class TrendResponse(BaseModel):
    points: List[TrendPoint]
    regressions: List[TrendRegression]
    summary: TrendSummary


class DashboardStats(BaseModel):
    total_runs: int
    success_rate_pct: Optional[float] = None
    avg_response_time_ms: Optional[float] = None
    active_vulnerabilities: int
    last_load_p95_ms: Optional[int] = None
    last_load_rps: Optional[float] = None
    sla_status: Literal["green", "yellow", "red", "unknown"]
    runs_last_7_days: int = 0


class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=1, max_length=256)
    password: str = Field(..., min_length=8, max_length=256)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    refresh_token: Optional[str] = None


class RefreshRequest(BaseModel):
    refresh_token: Optional[str] = None


class MeResponse(BaseModel):
    email: str
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    gender: Optional[str] = None
    phone: Optional[str] = None
    avatar_url: Optional[str] = None


class WorkspaceItem(BaseModel):
    id: str
    name: str


class CreateWorkspaceRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)


# --------------- Schedules (collection run cadence) ---------------
RunModeType = Literal[
    "api", "load", "security",
    "api+load", "api+security", "load+security", "api+load+security",
]


class CreateScheduleRequest(BaseModel):
    """Create a schedule for a collection/run plan. Stored per workspace."""
    workspace_id: Optional[str] = None
    name: str = Field("Unnamed", max_length=256)
    run_type: RunModeType = "api"
    collection_name: Optional[str] = Field(None, max_length=256)
    environment: Optional[str] = Field(None, max_length=64)
    schedule_cron: Optional[str] = Field(None, max_length=128)
    schedule_at: Optional[str] = Field(None, max_length=64)  # one-time ISO datetime
    timezone: str = Field("UTC", max_length=64)
    enabled: bool = True


class UpdateScheduleRequest(BaseModel):
    """Update schedule cadence/config. Next run is recalculated."""
    name: Optional[str] = Field(None, max_length=256)
    run_type: Optional[RunModeType] = None
    collection_name: Optional[str] = Field(None, max_length=256)
    environment: Optional[str] = Field(None, max_length=64)
    schedule_cron: Optional[str] = Field(None, max_length=128)
    schedule_at: Optional[str] = Field(None, max_length=64)
    timezone: Optional[str] = Field(None, max_length=64)
    enabled: Optional[bool] = None


class ScheduleCreateResponse(BaseModel):
    id: str
    next_run_at: Optional[str] = None


security = HTTPBearer(auto_error=False)
# Cookie name for httpOnly token (hybrid: frontend can use Bearer or cookie)
AUTH_COOKIE_NAME = "perfeto_token"
AUTH_COOKIE_MAX_AGE = 60 * 60 * 24 * 7  # 7 days for refresh; access is shorter


def _token_from_request(request: Request) -> Optional[str]:
    """Get token from Authorization Bearer or from httpOnly cookie (hybrid auth)."""
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        return auth_header[7:].strip()
    return request.cookies.get(AUTH_COOKIE_NAME)


def get_current_user(request: Request) -> str:
    token = _token_from_request(request)
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    email = auth.decode_token(token) or auth.get_email_from_api_key(token)
    if not email:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    if not auth.get_user_by_email(email):
        raise HTTPException(status_code=401, detail="User not found")
    return email


def resolve_workspace_for_user(
    workspace_id: Optional[str],
    email: str,
) -> str:
    """
    Resolve workspace_id to a validated id the user is allowed to access.
    Raises HTTP 403 if the user does not own the workspace.
    """
    workspaces.ensure_default_workspace_for_user(email)
    wid = workspace_id or workspaces.DEFAULT_WORKSPACE_ID
    if not workspaces.user_can_access_workspace(email, wid):
        raise HTTPException(status_code=403, detail="Access denied to this workspace")
    return wid


def validate_report_id(report_id: str) -> None:
    """Reject report_id that could lead to path traversal."""
    if not report_id or not REPORT_ID_PATTERN.match(report_id):
        raise HTTPException(
            status_code=400,
            detail="Invalid report id; use only letters, numbers, underscore, hyphen, and dot",
        )
    if ".." in report_id or "/" in report_id or "\\" in report_id:
        raise HTTPException(status_code=400, detail="Invalid report id")


def validate_safe_name(name: str, field: str = "name") -> None:
    """Reject names that could be used for path traversal or injection."""
    if not name or UNSAFE_PATH_RE.search(name):
        raise HTTPException(status_code=400, detail=f"Invalid {field}")


app = FastAPI(title="Perfeto API", version="1.0.0")

# Security: production flag for HSTS and error masking (must be defined before handlers that use it)
_PERFETO_ENV = os.environ.get("PERFETO_ENV", "").strip().lower()


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """In production, never expose stack traces or internal details to the client."""
    if _PERFETO_ENV == "production":
        return JSONResponse(
            status_code=500,
            content={"detail": "An unexpected error occurred. Please try again later."},
        )
    raise exc


# CSP strategy: API host returns JSON (no CSP). Only doc pages (/docs, /redoc) get CSP.
# When UI is on same origin, serve SPA with a strict CSP from your static server (no unsafe-inline for scripts).
# We do not set default-src on API routes to avoid breaking non-browser clients.
@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    if request.url.path.startswith("/docs") or request.url.path.startswith("/redoc"):
        # Swagger/ReDoc require inline scripts; scope CSP to doc pages only
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self' 'unsafe-inline' 'unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; frame-ancestors 'none'; base-uri 'self'"
        )
    if _PERFETO_ENV == "production":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains; preload"
    return response

_cors_origins = os.environ.get("PERFETO_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").strip().split(",")
_cors_origins = [o.strip() for o in _cors_origins if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


_SCHEDULER_INTERVAL_SEC = int(os.environ.get("PERFETO_SCHEDULER_INTERVAL_SEC", "60").strip()) if os.environ.get("PERFETO_SCHEDULER_INTERVAL_SEC", "60").strip().isdigit() else 60
_scheduler_thread: Optional[threading.Thread] = None
_scheduler_stop = threading.Event()


def _scheduler_loop() -> None:
    """Background loop: every PERFETO_SCHEDULER_INTERVAL_SEC, check due schedules and trigger runs (source=scheduled)."""
    while not _scheduler_stop.wait(_SCHEDULER_INTERVAL_SEC):
        try:
            _run_due_schedules()
        except Exception as e:
            logger.exception("Scheduler iteration failed: %s", e)


def _run_due_schedules() -> None:
    """Load all workspaces, for each due schedule register trigger (idempotency), run, advance next_run_at. Missed runs: skip (no catch-up)."""
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    for row in backend_db.workspace_list_all():
        email = (row.get("user_email") or "").strip()
        wid = (row.get("workspace_id") or "").strip()
        if not email or not wid:
            continue
        try:
            schedules = _load_schedules(wid, email)
        except Exception as e:
            logger.warning("Scheduler: could not load schedules for %s/%s: %s", email, wid, e)
            continue
        for s in schedules:
            if (s.get("status") or "") not in ("active",) or not s.get("enabled"):
                continue
            next_run_at = s.get("next_run_at")
            if not next_run_at:
                continue
            try:
                dt = _parse_schedule_at(next_run_at)
            except Exception:
                continue
            if not dt or dt > now_utc:
                continue
            scheduled_at_utc = dt.strftime("%Y-%m-%dT%H:%M:00Z")
            schedule_id = s.get("id") or ""
            if not schedule_id:
                continue
            if not backend_db.schedule_trigger_register(email, wid, schedule_id, scheduled_at_utc):
                continue
            run_err: Optional[Exception] = None
            try:
                req = RunRequest(**{
                    "timeout": perfeto.DEFAULT_TIMEOUT_S,
                    "vus": getattr(perfeto, "DEFAULT_VUS", 5),
                    "duration": getattr(perfeto, "DEFAULT_DURATION", 30),
                    **(s.get("run_options") or {}),
                    "scope": "collection",
                    "mode": s.get("run_type") or "api",
                    "workspace_id": wid,
                    "environment": s.get("environment"),
                    "collection_name": s.get("collection_name"),
                })
                resp = _run_tests_impl(req, email, "scheduled")
                resp = _apply_thresholds_and_pass_fail(req, resp)
                ui_status = resp.ui_status
                run_id = resp.run_id
                report_id = None
                if run_id:
                    run_row = backend_db.run_get(run_id)
                    if run_row and run_row.get("json_path"):
                        report_id = os.path.splitext(os.path.basename(run_row["json_path"]))[0]
                base_url = os.environ.get("PERFETO_APP_BASE_URL", "").strip().rstrip("/")
                report_url = f"{base_url}/reports?selected={report_id}" if base_url and report_id else None
                _after_run_export_and_alert(resp, wid, report_url=report_url)
            except Exception as e:
                run_err = e
                logger.exception("Scheduled run failed for schedule %s: %s", schedule_id, e)
                ui_status = "failed"
                run_id = None
                report_id = None
            run_at_iso = now_utc.isoformat().replace("+00:00", "Z")
            s["last_run_at"] = run_at_iso
            s["last_status"] = ui_status
            s["last_report_id"] = report_id
            s["last_error"] = str(run_err) if run_err is not None else None
            if s.get("schedule_cron"):
                try:
                    next_dt = _next_run_from_cron(s["schedule_cron"], s.get("timezone") or "UTC")
                    s["next_run_at"] = next_dt.isoformat().replace("+00:00", "Z") if next_dt else None
                except Exception:
                    s["next_run_at"] = None
            else:
                s["next_run_at"] = None
                s["status"] = "completed"
            _save_schedules(wid, email, schedules)


@app.on_event("startup")
def _start_scheduler() -> None:
    """Start background scheduler thread if enabled."""
    global _scheduler_thread
    if _scheduler_thread is not None:
        return
    _scheduler_stop.clear()
    _scheduler_thread = threading.Thread(target=_scheduler_loop, daemon=True)
    _scheduler_thread.start()
    logger.info("Scheduler started (interval=%ss)", _SCHEDULER_INTERVAL_SEC)


@app.on_event("shutdown")
def _stop_scheduler() -> None:
    """Signal scheduler thread to stop."""
    global _scheduler_stop
    _scheduler_stop.set()


@app.on_event("startup")
def _production_hardening_warn() -> None:
    """Warn if production mode but CORS still points at localhost."""
    if _PERFETO_ENV != "production":
        return
    if any("localhost" in o or "127.0.0.1" in o for o in _cors_origins):
        logger.warning(
            "PERFETO_ENV=production but PERFETO_CORS_ORIGINS contains localhost. "
            "Set PERFETO_CORS_ORIGINS to your frontend domain(s) for production."
        )


@app.get("/")
def root() -> Dict[str, Any]:
    """Root route so visiting the backend URL returns a helpful response instead of 404."""
    return {
        "name": "Perfeto API",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/api/health",
    }


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    """Avoid 404 when browser requests favicon from the API host."""
    from fastapi.responses import Response
    return Response(status_code=204)


@app.get("/api/health")
def health() -> Dict[str, str]:
    return {"status": "ok"}


# --------------- First-admin setup (production: no default admin seed) ---------------
class SetupStatusResponse(BaseModel):
    setup_complete: bool


class CreateAdminRequest(BaseModel):
    email: str = Field(..., min_length=1, max_length=256)
    password: str = Field(..., min_length=8, max_length=256)


@app.get("/api/setup/status", response_model=SetupStatusResponse)
def setup_status() -> SetupStatusResponse:
    """Call without auth. When false, only POST /api/setup/create-admin can create a user (production)."""
    return SetupStatusResponse(setup_complete=auth.setup_complete())


@app.post("/api/setup/create-admin")
def create_first_admin(req: CreateAdminRequest, request: Request) -> Dict[str, Any]:
    """One-time: create the first user (admin). Only allowed when no users exist. Rate-limited."""
    auth.check_rate_limit(request, req.email)
    if auth.setup_complete():
        raise HTTPException(status_code=400, detail="Setup already complete. Sign in or use Register.")
    user = auth.create_user(req.email, req.password)
    return {"email": user["email"], "message": "First admin created. You can sign in."}


@app.post("/api/register")
def register(req: RegisterRequest, request: Request) -> Dict[str, Any]:
    if _PERFETO_ENV == "production" and not auth.setup_complete():
        raise HTTPException(
            status_code=403,
            detail="No users yet. Use the one-time setup to create the first admin account.",
        )
    auth.check_rate_limit(request, req.email)
    user = auth.create_user(req.email, req.password)
    return {"email": user["email"], "message": "Registered. You can sign in."}


def _cookie_params() -> dict:
    """httpOnly, Secure in production, SameSite=Lax for CSRF protection."""
    secure = os.environ.get("PERFETO_ENV", "").strip().lower() == "production"
    return {
        "key": AUTH_COOKIE_NAME,
        "httponly": True,
        "secure": secure,
        "samesite": "lax",
        "max_age": AUTH_COOKIE_MAX_AGE,
    }


@app.post("/api/login", response_model=TokenResponse)
def login(request: Request, form: OAuth2PasswordRequestForm = Depends()):
    if _PERFETO_ENV == "production" and not auth.setup_complete():
        raise HTTPException(
            status_code=403,
            detail="No users yet. Use the one-time setup to create the first admin account.",
        )
    auth.check_rate_limit(request, form.username)
    user = auth.authenticate_user(form.username, form.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid email or password")
    access_token = auth.create_access_token(user["email"])
    refresh_token = auth.create_refresh_token(user["email"])
    response = JSONResponse(
        content={"access_token": access_token, "token_type": "bearer", "refresh_token": refresh_token}
    )
    # Set httpOnly cookie with access token (client can use credentials: 'include' and skip localStorage)
    response.set_cookie(value=access_token, **{**_cookie_params(), "max_age": 60 * auth.ACCESS_TOKEN_EXPIRE_MINUTES})
    # Optional: set refresh in separate cookie for /api/refresh; here we send in body for hybrid
    return response


@app.post("/api/logout")
def logout():
    """Clear auth cookie. No-op if not using cookies."""
    response = JSONResponse(content={"message": "Logged out"})
    response.delete_cookie(AUTH_COOKIE_NAME, samesite="lax")
    return response


@app.post("/api/refresh", response_model=TokenResponse)
def refresh(request: Request, body: Optional[RefreshRequest] = Body(None)):
    """Issue new access token from refresh token (body or cookie). Hybrid auth."""
    refresh_tok = request.cookies.get("perfeto_refresh")
    if not refresh_tok and body and body.refresh_token:
        refresh_tok = body.refresh_token
    if not refresh_tok:
        raise HTTPException(status_code=401, detail="Refresh token required")
    email = auth.decode_token(refresh_tok)
    if not email or not auth.get_user_by_email(email):
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token")
    access_token = auth.create_access_token(email)
    response = JSONResponse(content={"access_token": access_token, "token_type": "bearer"})
    response.set_cookie(value=access_token, **{**_cookie_params(), "max_age": 60 * auth.ACCESS_TOKEN_EXPIRE_MINUTES})
    return response


@app.get("/api/me", response_model=MeResponse)
def me(email: str = Depends(get_current_user)) -> MeResponse:
    user = auth.get_user_by_email(email) or {}
    return MeResponse(
        email=email,
        first_name=user.get("first_name") if isinstance(user, dict) else None,
        last_name=user.get("last_name") if isinstance(user, dict) else None,
        gender=user.get("gender") if isinstance(user, dict) else None,
        phone=user.get("phone") if isinstance(user, dict) else None,
        avatar_url=user.get("avatar_url") if isinstance(user, dict) else None,
    )


class CreateApiKeyRequest(BaseModel):
    name: Optional[str] = Field(None, max_length=128)


class ApiKeyCreatedResponse(BaseModel):
    id: str
    name: str
    key: str  # shown only once
    created_at: Optional[str] = None


class ApiKeyItem(BaseModel):
    id: str
    name: str
    created_at: Optional[str] = None


@app.post("/api/me/keys", response_model=ApiKeyCreatedResponse)
def create_api_key(
    body: Optional[CreateApiKeyRequest] = Body(None),
    email: str = Depends(get_current_user),
) -> ApiKeyCreatedResponse:
    """Create an API key for CI/integrations. The key is returned only once; store it securely."""
    import secrets
    name = (body.name if body else None) or "CI key"
    plain = "perfeto_" + secrets.token_urlsafe(24)
    key_hash = backend_db.api_key_hash(plain)
    key_id = backend_db.api_key_create(email, key_hash, name)
    created_at = None
    try:
        conn = backend_db.get_connection()
        try:
            row = conn.execute(
                "SELECT created_at FROM api_keys WHERE id = ?", (key_id,)
            ).fetchone()
            if row is not None:
                created_at = dict(row).get("created_at")
        finally:
            conn.close()
    except Exception:
        pass
    return ApiKeyCreatedResponse(id=key_id, name=name, key=plain, created_at=created_at)


@app.get("/api/me/keys", response_model=List[ApiKeyItem])
def list_api_keys(email: str = Depends(get_current_user)) -> List[ApiKeyItem]:
    """List API keys (masked); use for revocation."""
    items = backend_db.api_key_list(email)
    return [ApiKeyItem(id=x["id"], name=x["name"], created_at=x.get("created_at")) for x in items]


@app.delete("/api/me/keys/{key_id}")
def revoke_api_key(key_id: str, email: str = Depends(get_current_user)) -> Dict[str, str]:
    if not backend_db.api_key_revoke(key_id, email):
        raise HTTPException(status_code=404, detail="API key not found or already revoked")
    return {"message": "API key revoked"}


@app.get("/api/workspaces", response_model=List[WorkspaceItem])
def list_workspaces_endpoint(email: str = Depends(get_current_user)) -> List[WorkspaceItem]:
    workspaces.ensure_default_workspace_for_user(email)
    items = workspaces.list_workspaces(email)
    return [WorkspaceItem(id=w["id"], name=w["name"]) for w in items]


@app.post("/api/workspaces", response_model=WorkspaceItem)
def create_workspace_endpoint(
    body: CreateWorkspaceRequest, email: str = Depends(get_current_user)
) -> WorkspaceItem:
    name = (body.name or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Workspace name is required")
    w = workspaces.create_workspace(email, name)
    return WorkspaceItem(id=w["id"], name=w["name"])


# --------------- Agent auth (Bearer token bound to workspace) ---------------
def get_agent_from_bearer(credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)) -> Dict[str, Any]:
    """Resolve Bearer token to agent (id, workspace_id, user_email). Used by agent-only endpoints."""
    if not credentials or not credentials.credentials:
        raise HTTPException(status_code=401, detail="Agent token required (Authorization: Bearer <token>)")
    token_hash = backend_db.agent_token_hash(credentials.credentials)
    agent = backend_db.agent_token_get_by_hash(token_hash)
    if not agent:
        raise HTTPException(status_code=401, detail="Invalid or revoked agent token")
    return agent


# --------------- Agent tokens (user-managed, per workspace) ---------------
class CreateAgentTokenRequest(BaseModel):
    name: Optional[str] = Field(None, max_length=128)


class AgentTokenCreatedResponse(BaseModel):
    id: str
    name: str
    token: str  # shown only once
    created_at: Optional[str] = None


class AgentTokenItem(BaseModel):
    id: str
    name: str
    created_at: Optional[str] = None


@app.post("/api/workspaces/{workspace_id}/agent-tokens", response_model=AgentTokenCreatedResponse)
def create_agent_token(
    workspace_id: str,
    body: Optional[CreateAgentTokenRequest] = Body(None),
    email: str = Depends(get_current_user),
) -> AgentTokenCreatedResponse:
    """Create an agent token for this workspace. Use the token to run the private load agent. Token is returned only once."""
    wid = resolve_workspace_for_user(workspace_id, email)
    name = (body.name if body else None) or "Agent"
    token_id, plain = backend_db.agent_token_create(wid, email, name)
    created_at = None
    try:
        conn = backend_db.get_connection()
        try:
            row = conn.execute("SELECT created_at FROM agent_tokens WHERE id = ?", (token_id,)).fetchone()
            if row is not None:
                created_at = dict(row).get("created_at")
        finally:
            conn.close()
    except Exception:
        pass
    return AgentTokenCreatedResponse(id=token_id, name=name, token=plain, created_at=created_at)


@app.get("/api/workspaces/{workspace_id}/agent-tokens", response_model=List[AgentTokenItem])
def list_agent_tokens(
    workspace_id: str,
    email: str = Depends(get_current_user),
) -> List[AgentTokenItem]:
    wid = resolve_workspace_for_user(workspace_id, email)
    items = backend_db.agent_token_list(wid, email)
    return [AgentTokenItem(id=x["id"], name=x["name"], created_at=x.get("created_at")) for x in items]


@app.delete("/api/workspaces/{workspace_id}/agent-tokens/{token_id}")
def revoke_agent_token(
    workspace_id: str,
    token_id: str,
    email: str = Depends(get_current_user),
) -> Dict[str, str]:
    wid = resolve_workspace_for_user(workspace_id, email)
    if not backend_db.agent_token_revoke(token_id, email, wid):
        raise HTTPException(status_code=404, detail="Agent token not found or already revoked")
    return {"message": "Agent token revoked"}


# --------------- Jobs (control plane: queue, list, cancel) ---------------
class JobCreateResponse(BaseModel):
    job_id: str
    state: str = "queued"


class JobItem(BaseModel):
    id: str
    workspace_id: str
    state: str
    agent_id: Optional[str] = None
    run_id: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
    error_message: Optional[str] = None


class AgentClaimBody(BaseModel):
    max_concurrent: Optional[int] = Field(1, ge=1, le=16)


class AgentClaimResponse(BaseModel):
    job_id: str
    workspace_id: str
    user_email: str
    payload: Dict[str, Any]
    state: str = "running"


class AgentResultBody(BaseModel):
    payload: Dict[str, Any]  # run result (same shape as RunResponse.payload)
    ui_status: Literal["passed", "failed", "warning"] = "passed"
    run_id: Optional[str] = None


@app.post("/api/jobs", response_model=JobCreateResponse)
def create_job(
    req: RunRequest,
    email: str = Depends(get_current_user),
) -> JobCreateResponse:
    """Queue a run to be executed by an agent. Job state: queued → running → completed|failed|canceled."""
    workspace_id = resolve_workspace_for_user(req.workspace_id, email)
    payload_json = req.model_dump_json()
    job_id = backend_db.job_insert(workspace_id, email, payload_json)
    return JobCreateResponse(job_id=job_id, state="queued")


@app.get("/api/jobs", response_model=List[JobItem])
def list_jobs(
    workspace_id: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    email: str = Depends(get_current_user),
) -> List[JobItem]:
    jobs = backend_db.job_list(email, workspace_id=workspace_id, limit=limit)
    return [
        JobItem(
            id=j["id"],
            workspace_id=j["workspace_id"],
            state=j["state"],
            agent_id=j.get("agent_id"),
            run_id=j.get("run_id"),
            created_at=j.get("created_at"),
            updated_at=j.get("updated_at"),
            started_at=j.get("started_at"),
            finished_at=j.get("finished_at"),
            error_message=j.get("error_message"),
        )
        for j in jobs
    ]


@app.get("/api/jobs/{job_id}")
def get_job(
    job_id: str,
    email: str = Depends(get_current_user),
) -> Dict[str, Any]:
    job = backend_db.job_get(job_id)
    if not job or (job.get("user_email") or "").strip().lower() != email.strip().lower():
        raise HTTPException(status_code=404, detail="Job not found")
    return {
        "id": job["id"],
        "workspace_id": job["workspace_id"],
        "user_email": job["user_email"],
        "payload": json.loads(job["payload"]) if job.get("payload") else {},
        "state": job["state"],
        "agent_id": job.get("agent_id"),
        "run_id": job.get("run_id"),
        "created_at": job["created_at"],
        "updated_at": job["updated_at"],
        "started_at": job["started_at"],
        "finished_at": job["finished_at"],
        "error_message": job.get("error_message"),
    }


@app.post("/api/jobs/{job_id}/cancel")
def cancel_job(
    job_id: str,
    email: str = Depends(get_current_user),
) -> Dict[str, Any]:
    if not backend_db.job_cancel_if_pending(job_id, email):
        raise HTTPException(status_code=404, detail="Job not found or not cancelable")
    return {"message": "Job canceled"}


# --------------- Agent-only endpoints (Bearer agent token) ---------------
@app.post("/api/agents/claim")
def agent_claim_job(
    body: Optional[AgentClaimBody] = Body(None),
    agent: Dict[str, Any] = Depends(get_agent_from_bearer),
):
    """Agent pulls next queued job for its workspace. Concurrency limited by max_concurrent per agent. Returns 200 with job or 200 with job_id=null when none available."""
    max_concurrent = (body.max_concurrent if body else 1) or 1
    job = backend_db.job_claim_next(agent["workspace_id"], agent["id"], max_concurrent=max_concurrent)
    if not job:
        return JSONResponse(content={"job_id": None, "payload": None, "state": None}, status_code=200)
    payload = json.loads(job["payload"]) if job.get("payload") else {}
    return AgentClaimResponse(
        job_id=job["id"],
        workspace_id=job["workspace_id"],
        user_email=job["user_email"],
        payload=payload,
        state=job["state"],
    )


@app.get("/api/agents/workspace/files")
def agent_get_workspace_files(agent: Dict[str, Any] = Depends(get_agent_from_bearer)) -> Dict[str, Any]:
    """Return collection and env for the agent's workspace so it can run tests without control plane accessing targets."""
    workspace_id = agent["workspace_id"]
    user_email = agent["user_email"]
    reports_dir = workspaces.get_reports_dir(workspace_id, user_email)
    coll_file = workspaces.get_collection_file(workspace_id, user_email)
    env_file = workspaces.get_env_file(workspace_id, user_email)
    collection = {}
    env = {}
    if os.path.isfile(coll_file):
        try:
            collection = perfeto.read_json(coll_file)
        except Exception:
            pass
    if os.path.isfile(env_file):
        try:
            env = perfeto.read_json(env_file)
        except Exception:
            pass
    return {"collection": collection, "env": env, "workspace_id": workspace_id}


@app.post("/api/agents/jobs/{job_id}/result")
def agent_push_job_result(
    job_id: str,
    body: AgentResultBody,
    agent: Dict[str, Any] = Depends(get_agent_from_bearer),
) -> Dict[str, Any]:
    """Agent pushes run result. Backend saves report and run record; job state → completed or failed."""
    job = backend_db.job_get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if (job.get("agent_id") or "") != agent["id"]:
        raise HTTPException(status_code=403, detail="Job not assigned to this agent")
    if job.get("state") != "running":
        raise HTTPException(status_code=400, detail="Job not in running state")
    workspace_id = job["workspace_id"]
    user_email = job["user_email"]
    payload = body.payload or {}
    run_type = payload.get("type") or "load"
    prefix_map = {"functional": "api", "load": "load", "security": "security", "suite": "suite", "single": "single"}
    prefix = prefix_map.get(run_type, "run")
    reports_dir = workspaces.get_reports_dir(workspace_id, user_email)
    json_path, html_path = perfeto.save_run_and_report(payload, prefix, workspace_id, reports_dir)
    report_id = os.path.splitext(os.path.basename(json_path))[0]
    payload["report_id"] = report_id
    started_at = payload.get("started_at")
    finished_at = payload.get("finished_at")
    ui_status = body.ui_status or ("passed" if (payload.get("failed") or 0) == 0 else "failed")
    rid = backend_db.run_insert(
        workspace_id,
        user_email,
        run_type,
        started_at,
        finished_at,
        json_path,
        html_path,
        ui_status,
        run_id=body.run_id,
        state="completed",
        source="agent",
    )
    backend_db.job_update(
        job_id,
        state="completed" if ui_status == "passed" else "failed",
        run_id=rid,
        finished_at=perfeto.now_iso(),
    )
    return {"job_id": job_id, "state": "completed", "run_id": rid}


def _apply_thresholds_and_pass_fail(req: RunRequest, resp: RunResponse) -> RunResponse:
    """Apply configurable thresholds; set quality_gate on payload; FAIL run when auto_fail and gate failed. Sets passed for CLI/CI."""
    payload = resp.payload
    if not getattr(req, "auto_fail_on_threshold", False) and not getattr(req, "thresholds", None) and getattr(req, "sla_p95_ms_max", None) is None and getattr(req, "sla_error_pct_max", None) is None:
        return RunResponse(ui_status=resp.ui_status, payload=payload, run_id=resp.run_id, passed=(resp.ui_status == "passed"))
    from perfeto.intelligence.quality_gate import evaluate_quality_gate
    t = req.thresholds or {}
    p95_max = t.get("p95_ms_max") if t else None
    if p95_max is None and getattr(req, "sla_p95_ms_max", None) is not None:
        p95_max = req.sla_p95_ms_max
    err_max = t.get("error_rate_pct_max") if t else None
    if err_max is None and getattr(req, "sla_error_pct_max", None) is not None:
        err_max = req.sla_error_pct_max
    q = evaluate_quality_gate(
        payload,
        p95_ms_max=p95_max,
        p99_ms_max=t.get("p99_ms_max") if t else None,
        avg_ms_max=t.get("avg_ms_max") if t else None,
        fail_rate_pct_max=float(err_max) if err_max is not None else 5.0,
        rps_min=t.get("rps_min") if t else None,
        per_endpoint=t.get("per_endpoint") if t else None,
    )
    payload["quality_gate"] = q
    ui_status = resp.ui_status
    # SLA limits on their own were already applied to the load result (perfeto.execution).
    only_sla = not req.thresholds and (req.sla_p95_ms_max is not None or req.sla_error_pct_max is not None)
    if req.auto_fail_on_threshold and not only_sla and not q.get("passed", True):
        ui_status = "failed"
    if payload.get("scores"):
        payload["scores"].update(quality_gate="PASSED" if q["passed"] else "FAILED", failure_reasons=q["reasons"])
    _update_saved_run(resp.run_id, payload, ui_status)
    passed = (ui_status == "passed")
    return RunResponse(ui_status=ui_status, payload=payload, run_id=resp.run_id, passed=passed)


def _update_saved_run(run_id: Optional[str], payload: Dict[str, Any], ui_status: str) -> None:
    """The limits are applied after the run was saved: store the final result in its report and run record too."""
    payload["ui_status"] = ui_status
    run = backend_db.run_get(run_id) if run_id else None
    if not run or not run.get("json_path"):
        return
    try:
        perfeto.write_json(run["json_path"], {k: v for k, v in payload.items() if k != "report_id"})
        if run.get("html_path"):
            with open(run["html_path"], "w", encoding="utf-8") as f:
                f.write(perfeto.generate_report(payload))
        backend_db.run_update(run_id, status=ui_status)
    except Exception as e:
        logger.warning("could not update saved report run_id=%s err=%s", run_id, e)


def _after_run_export_and_alert(
    resp: RunResponse,
    workspace_id: str,
    report_url: Optional[str] = None,
) -> None:
    """Fire-and-forget: export metrics (if enabled) and send alert on threshold breach."""
    try:
        metrics_export.export_run_metrics(resp.run_id, workspace_id, resp.payload)
    except Exception as e:
        logger.warning("metrics_export failed run_id=%s err=%s", resp.run_id, e)
    qg = (resp.payload or {}).get("quality_gate") or {}
    if not qg.get("passed", True):
        try:
            report_id = (resp.payload or {}).get("report_id")
            alerts.notify_threshold_breach(
                resp.run_id,
                workspace_id,
                report_id,
                report_url,
                qg,
            )
        except Exception as e:
            logger.warning("alert on threshold breach failed run_id=%s err=%s", resp.run_id, e)


@app.post("/api/run", response_model=RunResponse)
def run_tests(req: RunRequest, request: Request, email: str = Depends(get_current_user)) -> RunResponse:
    """
    High-level run endpoint used by the UI.
    Throttled: per-user and per-IP hourly limit, daily quota, max 1 concurrent run per user.
    Returns passed=true/false for CLI/CI exit code. Run outcome FAIL when auto_fail_on_threshold and threshold breached.
    """
    if req.schedule_at or req.schedule_cron:
        return _schedule_run(req, email)
    _check_run_limits(request, email)
    _record_run_start(request, email)
    resp = _run_tests_impl(req, email, "manual")
    resp = _apply_thresholds_and_pass_fail(req, resp)
    workspace_id = resolve_workspace_for_user(req.workspace_id, email)
    report_id = (resp.payload or {}).get("report_id")
    base_url = str(request.base_url).rstrip("/")
    report_url = f"{base_url}/reports?selected={report_id}" if report_id else None
    _after_run_export_and_alert(resp, workspace_id, report_url=report_url)
    return resp


# Options of a run that are stored with a schedule created from it.
_RUN_OPTION_FIELDS = {
    "timeout", "vus", "duration", "ramp_up_s", "stages", "think_time_ms", "think_time_min_ms", "think_time_max_ms",
    "weights", "auto_fail_on_threshold", "thresholds", "sla_p95_ms_max", "sla_error_pct_max",
    "stress_mode", "stress_error_rate_pct", "stress_step_vus", "stress_step_duration_s", "stress_max_duration_s",
    "security_active_scan", "security_injection_detection", "security_parameter_fuzzing",
    "security_dependency_cve_scan", "security_tls_validation", "security_include_writes",
}


def _schedule_run(req: RunRequest, email: str) -> RunResponse:
    """Store the run, with all its options, as a schedule."""
    if req.scope != "collection":
        # Its headers and body can hold tokens and passwords, which must not be stored.
        raise HTTPException(status_code=400, detail="Scheduling is only available for collections, not for a manual API test.")
    _run_options(req)  # reject invalid options now, not when the schedule is due
    created = _create_schedule(
        CreateScheduleRequest(
            workspace_id=req.workspace_id,
            name=f"{req.collection_name or 'All collections'} ({req.mode})"[:256],
            run_type=req.mode,
            collection_name=req.collection_name,
            environment=req.environment,
            schedule_cron=req.schedule_cron,
            schedule_at=req.schedule_at,
            timezone=req.schedule_timezone,
        ),
        email,
        req.model_dump(include=_RUN_OPTION_FIELDS, exclude_none=True),
    )
    return RunResponse(
        ui_status="passed",
        payload={
            "type": "scheduled",
            "schedule_id": created.id,
            "schedule_at": req.schedule_at,
            "schedule_cron": req.schedule_cron,
            "next_run_at": created.next_run_at,
        },
    )


def _run_options(req: RunRequest) -> Dict[str, Any]:
    """Arguments for perfeto.run_selected_tests, within the server's caps."""
    cap_vus = _cap_vus()
    if req.vus is not None and req.vus > cap_vus:
        raise HTTPException(status_code=400, detail=f"vus cannot exceed {cap_vus} (safety cap)")
    stages = [
        {k: min(v, cap_vus) if k in ("vus", "start_vus", "end_vus") and isinstance(v, int) else v for k, v in s.items()}
        for s in req.stages or []
    ]
    load_options: Dict[str, Any] = {
        "ramp_up_s": req.ramp_up_s or 0,
        "stages": stages or None,
        "think_time_ms": req.think_time_ms,
        "think_time_min_ms": req.think_time_min_ms,
        "think_time_max_ms": req.think_time_max_ms,
        "weights": req.weights,
    }
    if req.stress_mode:
        load_options["stress"] = {
            "enabled": True,
            "error_rate_pct": req.stress_error_rate_pct,
            "step_vus": req.stress_step_vus,
            "step_duration_s": req.stress_step_duration_s,
            "max_duration_s": min(req.stress_max_duration_s or 60, _cap_duration()),
            "max_vus": cap_vus,
        }
    sla = None
    if req.sla_p95_ms_max is not None or req.sla_error_pct_max is not None:
        sla = {"p95_ms_max": req.sla_p95_ms_max, "error_pct_max": req.sla_error_pct_max}
    return {
        "vus": min(req.vus or 5, cap_vus),
        "duration_s": min(req.duration or 30, _cap_duration()),
        "load_options": load_options,
        "sla": sla,
        "fail_on_sla_breach": req.auto_fail_on_threshold,
        "advanced_security": {
            "active_scan": req.security_active_scan,
            "injection_detection": req.security_injection_detection,
            "parameter_fuzzing": req.security_parameter_fuzzing,
            "dependency_cve_scan": req.security_dependency_cve_scan,
            "tls_validation": req.security_tls_validation,
        },
        "probe_writes": req.security_include_writes,
    }


def _run_tests_impl(req: RunRequest, email: str, run_source: str) -> RunResponse:
    """Core run logic. Used by POST /api/run (run_source='manual') and by scheduler (run_source='scheduled')."""
    workspace_id_for_log = req.workspace_id or "default"
    target_for_log = (req.collection_name or str(req.url) or "")[:200]
    logger.info("run_start user=%s workspace=%s mode=%s target=%s", email, workspace_id_for_log, req.mode, target_for_log)
    run_started_at = time.time()
    try:
        if req.scope == "single":
            if not req.url:
                raise HTTPException(status_code=400, detail="url is required when scope is 'single'")
            _validate_load_domains([str(req.url)])
            method = (req.method or "GET").upper()
            if req.mode != "api":
                path = urllib.parse.urlsplit(str(req.url)).path or "/"
                target = perfeto.RequestDef(
                    name_path=f"{method} {path}", method=method, url=str(req.url), headers=dict(req.headers or {}), body=req.body
                )
                payload, ui_status = perfeto.run_selected_tests(
                    [target], {}, req.mode, min(req.timeout, _cap_timeout()),
                    body_chars=perfeto.http.SAVED_BODY_CHARS_SINGLE, **_run_options(req),
                )
                payload["request"] = {"method": method, "url": str(req.url)}
                return _save_run(req, email, run_source, payload, ui_status, str(req.url)[:500])
            result = perfeto.http_request(
                method=method,
                url=str(req.url),
                headers=dict(req.headers or {}),
                body=req.body,
                timeout_s=req.timeout,
            )
            ui_status: Literal["passed", "failed", "warning"] = "passed" if result.ok else "failed"
            started_at = perfeto.now_iso()
            finished_at = perfeto.now_iso()
            payload: Dict[str, Any] = {
                "type": "single",
                "started_at": started_at,
                "finished_at": finished_at,
                "url": str(req.url),
                "method": method,
                "ok": result.ok,
                "status": result.status,
                "elapsed_ms": result.elapsed_ms,
                "error": result.error,
                "headers": result.headers,
                "body_preview": result.body_text[:perfeto.http.SAVED_BODY_CHARS_SINGLE] if result.body_text else "",
            }
            workspace_id = resolve_workspace_for_user(req.workspace_id, email)
            reports_dir = workspaces.get_reports_dir(workspace_id, email)
            json_path, html_path = perfeto.save_run_and_report(payload, "single", workspace_id, reports_dir)
            payload["report_id"] = os.path.splitext(os.path.basename(json_path))[0]
            targets = str(req.url)[:500] if req.url else None
            audit_params = json.dumps({"timeout": req.timeout})
            run_id = backend_db.run_insert(workspace_id, email, "single", started_at, finished_at, json_path, html_path, ui_status, targets=targets, params=audit_params, source=run_source)
            return RunResponse(ui_status=ui_status, payload=payload, run_id=run_id)

        # Collection‑based flows use the existing Perfeto runners.
        workspace_id = resolve_workspace_for_user(req.workspace_id, email)
        coll_file = workspaces.get_collection_file(workspace_id, email)
        env_file = workspaces.get_env_file(workspace_id, email)
        all_reqs, env, collection_checks = perfeto.load_project_collection_env(
            workspace_id, req.environment, collection_file=coll_file, env_file=env_file
        )
        # Optionally restrict to one collection (group) by name_path prefix
        if req.collection_name and (req.collection_name or "").strip():
            cn = (req.collection_name or "").strip()
            def in_collection(r: Any) -> bool:
                np = r.name_path or ""
                if np == cn or np.startswith(cn + "/"):
                    return True
                if cn == "Default" and "/" not in np:
                    return True
                return False
            all_reqs = [r for r in all_reqs if in_collection(r)]
            if not all_reqs:
                raise HTTPException(
                    status_code=400,
                    detail=f"No requests in collection '{cn}'. Add requests or choose another collection.",
                )
        else:
            # Running everything: copies in built collections would only repeat their originals.
            stored = (_load_collection_json_optional(workspace_id, email) or {}).get("requests") or []
            paths = {r.get("name_path") for r in stored}
            repeated = {r.get("name_path") for r in stored if r.get("copied_from") in paths}
            all_reqs = [r for r in all_reqs if r.name_path not in repeated]
        collection_urls = [getattr(r, "url", "") for r in all_reqs if getattr(r, "url", None)]
        _validate_load_domains(collection_urls)
        payload, ui_status = perfeto.run_selected_tests(
            all_reqs, env, req.mode, min(req.timeout, _cap_timeout()),
            collection_checks=collection_checks, **_run_options(req),
        )
        return _save_run(req, email, run_source, payload, ui_status, (req.collection_name or "").strip())

    except SystemExit as e:
        # perfeto.die() raises SystemExit; surface as 400 for the UI
        raise HTTPException(status_code=400, detail=str(e)) from e
    finally:
        if run_source != "scheduled":
            _record_run_end(email)
        duration_s = round(time.time() - run_started_at, 2)
        logger.info("run_end user=%s workspace=%s mode=%s duration_s=%s source=%s", email, workspace_id_for_log, req.mode, duration_s, run_source)


def _save_run(
    req: RunRequest, email: str, run_source: str, payload: Dict[str, Any], ui_status: str, targets: str
) -> RunResponse:
    """Store the report and the run record (audit: who, targets, params) of run_selected_tests."""
    workspace_id = resolve_workspace_for_user(req.workspace_id, email)
    kind = req.mode if "+" not in req.mode else "suite"
    reports_dir = workspaces.get_reports_dir(workspace_id, email)
    json_path, html_path = perfeto.save_run_and_report(payload, kind, workspace_id, reports_dir)
    payload["report_id"] = os.path.splitext(os.path.basename(json_path))[0]
    params = {"mode": req.mode, **req.model_dump(include=_RUN_OPTION_FIELDS, exclude_defaults=True)}
    run_id = backend_db.run_insert(
        workspace_id, email, kind, payload.get("started_at"), payload.get("finished_at"), json_path, html_path, ui_status,
        targets=targets, params=json.dumps(params), source=run_source,
    )
    return RunResponse(ui_status=ui_status, payload=payload, run_id=run_id)


@app.get("/api/collections", response_model=List[CollectionSummary])
def list_collections(
    workspace_id: Optional[str] = None,
    email: str = Depends(get_current_user),
) -> List[CollectionSummary]:
    """Return grouped collection requests. Empty list when workspace has no collection file (no 404)."""
    wid = resolve_workspace_for_user(workspace_id, email)
    data = _load_collection_json_optional(wid, email)
    if not data:
        return []

    requests_list = data.get("requests") or []
    grouped: Dict[str, List[RequestSummary]] = {}
    for r in requests_list:
        np = (r.get("name_path") or "").strip()
        # Treat name_path with no "/" as belonging to group "Default" (avoid showing request names as collection names)
        if "/" in np:
            group = (np.split("/", 1)[0] or "Default").strip()
        else:
            group = "Default"
        grouped.setdefault(group, []).append(
            RequestSummary(
                name_path=np, method=r.get("method") or "GET", url=r.get("url") or "", copied_from=r.get("copied_from"),
            )
        )

    out: List[CollectionSummary] = []
    for name, items in sorted(grouped.items(), key=lambda kv: kv[0].lower()):
        out.append(CollectionSummary(name=name, requests=items))
    return out


class RunStatusResponse(BaseModel):
    id: str
    state: str  # queued | running | completed | failed
    run_type: Optional[str] = None
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
    status: Optional[str] = None
    workspace_id: Optional[str] = None


@app.get("/api/runs/{run_id}", response_model=RunStatusResponse)
def get_run_status(run_id: str, email: str = Depends(get_current_user)) -> RunStatusResponse:
    """Get run status by id (for polling async runs). Returns 404 if not found or not owned by user."""
    row = backend_db.run_get(run_id)
    if not row or (row.get("user_email") or "").strip().lower() != email.strip().lower():
        raise HTTPException(status_code=404, detail="Run not found")
    return RunStatusResponse(
        id=row["id"],
        state=row.get("state") or "completed",
        run_type=row.get("run_type"),
        started_at=row.get("started_at"),
        finished_at=row.get("finished_at"),
        status=row.get("status"),
        workspace_id=row.get("workspace_id"),
    )


# --------------- Schedules API (collection run cadence) ---------------
def _load_schedules(workspace_id: str, email: str) -> List[Dict[str, Any]]:
    path = workspaces.get_schedules_file(workspace_id, email)
    if not os.path.isfile(path):
        return []
    try:
        data = perfeto.read_json(path)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_schedules(workspace_id: str, email: str, schedules: List[Dict[str, Any]]) -> None:
    path = workspaces.get_schedules_file(workspace_id, email)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    perfeto.write_json(path, schedules)


def _next_run_from_cron(cron_expr: str, timezone_str: str) -> Optional[datetime.datetime]:
    """Validate cron and return next run datetime in UTC. Raises HTTPException if invalid."""
    try:
        from croniter import croniter
    except ImportError:
        raise HTTPException(status_code=500, detail="Server missing croniter; cannot validate cron.")
    if not cron_expr or not cron_expr.strip():
        raise HTTPException(status_code=400, detail="schedule_cron is required when not using schedule_at")
    cron_expr = cron_expr.strip()
    if not croniter.is_valid(cron_expr):
        raise HTTPException(status_code=400, detail="Invalid cron expression")
    try:
        import zoneinfo
        tz = zoneinfo.ZoneInfo(timezone_str)
    except Exception:
        raise HTTPException(status_code=400, detail=f"Invalid timezone: {timezone_str}")
    now = datetime.datetime.now(tz)
    it = croniter(cron_expr, now)
    next_run = it.get_next(datetime.datetime)
    return next_run.astimezone(datetime.timezone.utc)


def _parse_schedule_at(iso_str: str) -> Optional[datetime.datetime]:
    """Parse ISO datetime; return None if invalid."""
    if not iso_str or not iso_str.strip():
        return None
    try:
        dt = datetime.datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.timezone.utc)
        return dt
    except Exception:
        return None


def _compute_next_run_for_schedule(s: Dict[str, Any]) -> Optional[datetime.datetime]:
    """Compute next run time for a schedule dict. Returns None for one-time past or invalid."""
    cron = (s.get("schedule_cron") or "").strip()
    at = (s.get("schedule_at") or "").strip()
    tz_str = (s.get("timezone") or "UTC").strip()
    if cron:
        try:
            return _next_run_from_cron(cron, tz_str)
        except HTTPException:
            return None
    if at:
        dt = _parse_schedule_at(at)
        if not dt:
            return None
        now_utc = datetime.datetime.now(datetime.timezone.utc)
        return dt if dt > now_utc else None
    return None


@app.get("/api/schedules")
def list_schedules(
    workspace_id: Optional[str] = Query(None),
    email: str = Depends(get_current_user),
) -> List[Dict[str, Any]]:
    """List schedules for the given workspace. Schedules are stored per workspace only. Excludes soft-deleted."""
    wid = resolve_workspace_for_user(workspace_id, email)
    items = _load_schedules(wid, email)
    return [s for s in items if (s.get("status") or "") != "deleted"]


@app.post("/api/schedules", response_model=ScheduleCreateResponse)
def create_schedule(
    req: CreateScheduleRequest,
    email: str = Depends(get_current_user),
) -> ScheduleCreateResponse:
    """Create a schedule. Returns schedule ID and next run time. Validates cron and rejects past next-run."""
    return _create_schedule(req, email)


def _create_schedule(
    req: CreateScheduleRequest, email: str, run_options: Optional[Dict[str, Any]] = None
) -> ScheduleCreateResponse:
    wid = resolve_workspace_for_user(req.workspace_id, email)
    cron = (req.schedule_cron or "").strip()
    at = (req.schedule_at or "").strip()
    if not cron and not at:
        raise HTTPException(status_code=400, detail="Provide either schedule_cron or schedule_at")
    if cron and at:
        raise HTTPException(status_code=400, detail="Provide either schedule_cron or schedule_at, not both")

    next_run_at: Optional[datetime.datetime] = None
    if cron:
        next_run_at = _next_run_from_cron(cron, req.timezone or "UTC")
    else:
        next_run_at = _parse_schedule_at(at)
        if not next_run_at:
            raise HTTPException(status_code=400, detail="Invalid schedule_at; use ISO 8601 datetime")
        now_utc = datetime.datetime.now(datetime.timezone.utc)
        if next_run_at <= now_utc:
            raise HTTPException(status_code=400, detail="schedule_at must be in the future")

    next_run_iso = next_run_at.isoformat().replace("+00:00", "Z") if next_run_at else None
    schedule_id = str(__import__("uuid").uuid4())
    created_at = (datetime.datetime.now(datetime.timezone.utc)).isoformat().replace("+00:00", "Z")

    name = (req.name or "Unnamed").strip() or "Unnamed"
    payload: Dict[str, Any] = {
        "id": schedule_id,
        "workspace_id": wid,
        "name": name,
        "run_type": req.run_type,
        "collection_name": req.collection_name or None,
        "environment": req.environment or None,
        "run_options": run_options,
        "schedule_cron": cron or None,
        "schedule_at": at or None,
        "timezone": req.timezone or "UTC",
        "enabled": req.enabled,
        "created_at": created_at,
        "next_run_at": next_run_iso,
        "last_run_at": None,
        "last_status": None,
        "last_report_id": None,
        "last_error": None,
        "status": "active" if req.enabled else "paused",
    }
    schedules = _load_schedules(wid, email)
    schedules.append(payload)
    _save_schedules(wid, email, schedules)
    return ScheduleCreateResponse(id=schedule_id, next_run_at=next_run_iso)


@app.patch("/api/schedules/{schedule_id}")
def update_schedule(
    schedule_id: str,
    req: UpdateScheduleRequest,
    workspace_id: Optional[str] = Query(None),
    email: str = Depends(get_current_user),
) -> Dict[str, Any]:
    """Update schedule cadence/config. Next run is recalculated. Access scoped to workspace."""
    wid = resolve_workspace_for_user(workspace_id, email)
    schedules = _load_schedules(wid, email)
    idx = next((i for i, s in enumerate(schedules) if (s.get("id") or "") == schedule_id), None)
    if idx is None:
        raise HTTPException(status_code=404, detail="Schedule not found")
    s = schedules[idx]
    if (s.get("status") or "") == "deleted":
        raise HTTPException(status_code=404, detail="Schedule not found")

    if req.name is not None:
        s["name"] = (req.name or "Unnamed").strip() or "Unnamed"
    if req.run_type is not None:
        s["run_type"] = req.run_type
    if req.collection_name is not None:
        s["collection_name"] = req.collection_name or None
    if req.environment is not None:
        s["environment"] = req.environment or None
    if req.timezone is not None:
        s["timezone"] = req.timezone or "UTC"
    if req.enabled is not None:
        s["enabled"] = req.enabled
        s["status"] = "active" if req.enabled else "paused"

    if req.schedule_cron is not None or req.schedule_at is not None:
        cron = (req.schedule_cron or s.get("schedule_cron") or "").strip()
        at = (req.schedule_at if req.schedule_at is not None else s.get("schedule_at") or "").strip()
        if cron and at:
            raise HTTPException(status_code=400, detail="Provide either schedule_cron or schedule_at, not both")
        if not cron and not at:
            raise HTTPException(status_code=400, detail="Provide either schedule_cron or schedule_at")
        if cron:
            s["schedule_cron"] = cron
            s["schedule_at"] = None
            next_run = _next_run_from_cron(cron, s.get("timezone") or "UTC")
            s["next_run_at"] = next_run.isoformat().replace("+00:00", "Z") if next_run else None
        else:
            s["schedule_at"] = at
            s["schedule_cron"] = None
            next_run = _parse_schedule_at(at)
            if not next_run:
                raise HTTPException(status_code=400, detail="Invalid schedule_at; use ISO 8601 datetime")
            now_utc = datetime.datetime.now(datetime.timezone.utc)
            if next_run <= now_utc:
                raise HTTPException(status_code=400, detail="schedule_at must be in the future")
            s["next_run_at"] = next_run.isoformat().replace("+00:00", "Z")

    _save_schedules(wid, email, schedules)
    return schedules[idx]


@app.delete("/api/schedules/{schedule_id}")
def delete_schedule(
    schedule_id: str,
    workspace_id: Optional[str] = Query(None),
    email: str = Depends(get_current_user),
) -> Dict[str, Any]:
    """Soft-delete a schedule. It no longer appears in list and will not be triggered."""
    wid = resolve_workspace_for_user(workspace_id, email)
    schedules = _load_schedules(wid, email)
    idx = next((i for i, s in enumerate(schedules) if (s.get("id") or "") == schedule_id), None)
    if idx is None:
        raise HTTPException(status_code=404, detail="Schedule not found")
    s = schedules[idx]
    s["status"] = "deleted"
    s["enabled"] = False
    _save_schedules(wid, email, schedules)
    return {"id": schedule_id, "status": "deleted"}


@app.post("/api/schedules/{schedule_id}/{action}")
def schedule_action(
    schedule_id: str,
    action: Literal["pause", "resume", "cancel"],
    workspace_id: Optional[str] = Query(None),
    email: str = Depends(get_current_user),
) -> Dict[str, Any]:
    """Pause, resume, or cancel a schedule. Returns updated schedule. Access scoped to workspace."""
    wid = resolve_workspace_for_user(workspace_id, email)
    schedules = _load_schedules(wid, email)
    idx = next((i for i, s in enumerate(schedules) if (s.get("id") or "") == schedule_id), None)
    if idx is None:
        raise HTTPException(status_code=404, detail="Schedule not found")
    s = schedules[idx]
    if (s.get("status") or "") == "deleted":
        raise HTTPException(status_code=404, detail="Schedule not found")
    if action == "pause":
        s["status"] = "paused"
        s["enabled"] = False
    elif action == "resume":
        s["status"] = "active"
        s["enabled"] = True
    elif action == "cancel":
        s["status"] = "cancelled"
    else:
        raise HTTPException(status_code=400, detail="Invalid action")
    _save_schedules(wid, email, schedules)
    return schedules[idx]


def _suite_parts(data: Dict[str, Any]) -> List[str]:
    """The tests a combined run consists of."""
    return [k for k in ("api", "load", "security") if data.get(k)] if data.get("type") == "suite" else []


def _report_status(data: Dict[str, Any]) -> Optional[str]:
    """Result of a saved run. Reports from older versions do not contain it, so it is worked out from the numbers."""
    if data.get("ui_status"):
        return str(data["ui_status"])
    r_type = data.get("type")
    if r_type == "single":
        return "passed" if data.get("ok") else "failed"
    if r_type not in ("functional", "load", "security", "suite"):
        return None
    tests = [data[k] for k in _suite_parts(data)] if r_type == "suite" else [data]
    try:
        if sum(int(t.get("failed") or 0) for t in tests) > 0:
            return "failed"
        return "warning" if sum(int(t.get("weak_or_missing") or 0) for t in tests) > 0 else "passed"
    except Exception:
        return None


@app.get("/api/reports", response_model=List[ReportSummary])
def list_reports(
    workspace_id: Optional[str] = None,
    email: str = Depends(get_current_user),
) -> List[ReportSummary]:
    """List historical reports from the workspace reports directory."""
    wid = resolve_workspace_for_user(workspace_id, email)
    reports_dir = workspaces.get_reports_dir(wid, email)
    summaries: List[ReportSummary] = []

    if not os.path.isdir(reports_dir):
        return []

    for fname in sorted(os.listdir(reports_dir)):
        if not fname.endswith(".json"):
            continue
        path = os.path.join(reports_dir, fname)
        try:
            data = perfeto.read_json(path)
        except Exception:
            continue
        if not isinstance(data, dict):
            continue

        r_type = str(data.get("type") or "run")
        started = str(data["started_at"]) if data.get("started_at") else None
        finished = str(data["finished_at"]) if data.get("finished_at") else None

        primary_collection: Optional[str] = None
        try:
            if r_type in ("functional", "load", "security", "suite"):
                tests = [data[k] for k in _suite_parts(data)] if r_type == "suite" else [data]
                names = [
                    name
                    for t in tests
                    for name in [*(r.get("name_path") for r in (t.get("results") or t.get("findings") or [])[:1]), *list(t.get("by_request") or {})[:1]]
                    if name
                ]
                primary_collection = str(names[0]).split("/", 1)[0] if names else None
            elif r_type == "single":
                url = data.get("url") or ""
                primary_collection = (url[:80] + "…") if len(url) > 80 else url if url else None
        except Exception:
            primary_collection = None
        if isinstance(data.get("request"), dict):  # manual run with load or security tests
            primary_collection = str(data["request"].get("url") or "")[:80] or None

        summaries.append(
            ReportSummary(
                id=fname.rsplit(".", 1)[0],
                filename=fname,
                type=r_type,
                started_at=started,
                finished_at=finished,
                primary_collection=primary_collection,
                status=_report_status(data),
                parts=_suite_parts(data),
            )
        )

    # Sort newest first by started_at when available
    summaries.sort(key=lambda r: (r.started_at or ""), reverse=True)
    return summaries


def _sla_p95_green_ms() -> int:
    v = os.environ.get("PERFETO_SLA_P95_GREEN_MS", "200").strip()
    return int(v) if v.isdigit() else 200


def _sla_p95_yellow_ms() -> int:
    v = os.environ.get("PERFETO_SLA_P95_YELLOW_MS", "500").strip()
    return int(v) if v.isdigit() else 500


def _compute_dashboard_stats(reports_dir: str) -> DashboardStats:
    total_runs = 0
    passed_count = 0
    runs_last_7_days = 0
    avg_response_time_ms: Optional[float] = None
    active_vulnerabilities = 0
    last_load_p95_ms: Optional[int] = None
    last_load_rps: Optional[float] = None
    now = time.time()
    seven_days_ago = now - (7 * 24 * 3600)

    if not os.path.isdir(reports_dir):
        return DashboardStats(
            total_runs=0,
            success_rate_pct=None,
            avg_response_time_ms=None,
            active_vulnerabilities=0,
            last_load_p95_ms=None,
            last_load_rps=None,
            sla_status="unknown",
            runs_last_7_days=0,
        )

    files = sorted(
        [f for f in os.listdir(reports_dir) if f.endswith(".json")],
        key=lambda f: os.path.getmtime(os.path.join(reports_dir, f)),
        reverse=True,
    )[:150]

    last_security_vulns: Optional[int] = None
    last_func_avg: Optional[float] = None

    for fname in files:
        path = os.path.join(reports_dir, fname)
        try:
            data = perfeto.read_json(path)
        except Exception:
            continue
        if not isinstance(data, dict):
            continue
        r_type = str(data.get("type") or "run")
        started = data.get("started_at")
        total_runs += 1

        status_val: Optional[str] = None
        try:
            if r_type == "functional":
                failed = int(data.get("failed", 0))
                status_val = "passed" if failed == 0 else "failed"
            elif r_type == "load":
                failed = int(data.get("failed", 0))
                status_val = "passed" if failed == 0 else "failed"
            elif r_type == "security":
                weak = int(data.get("weak_or_missing", 0))
                status_val = "passed" if weak == 0 else "warning"
            elif r_type == "suite":
                failed_total = sum(int((data.get(k) or {}).get("failed", 0)) for k in ("api", "load"))
                weak_total = int((data.get("security") or {}).get("weak_or_missing", 0))
                status_val = "failed" if failed_total > 0 else ("warning" if weak_total > 0 else "passed")
            elif r_type == "single":
                status_val = "passed" if data.get("ok") else "failed"
        except Exception:
            status_val = None
        status_val = data.get("ui_status") or status_val

        if status_val == "passed":
            passed_count += 1

        if started:
            try:
                dt = datetime.datetime.fromisoformat(str(started).replace("Z", "+00:00"))
                if dt.timestamp() >= seven_days_ago:
                    runs_last_7_days += 1
            except Exception:
                pass

        if last_func_avg is None and r_type == "functional":
            v = data.get("avg_ms")
            if isinstance(v, (int, float)):
                last_func_avg = float(v)
        if last_func_avg is None and r_type == "suite":
            v = (data.get("api") or {}).get("avg_ms")
            if isinstance(v, (int, float)):
                last_func_avg = float(v)

        if last_load_p95_ms is None and r_type == "load":
            p95 = data.get("p95_ms")
            rps = data.get("rps")
            if isinstance(p95, (int, float)):
                last_load_p95_ms = int(p95)
            if isinstance(rps, (int, float)):
                last_load_rps = float(rps)
        if last_load_p95_ms is None and r_type == "suite":
            load_part = data.get("load") or {}
            p95 = load_part.get("p95_ms")
            rps = load_part.get("rps")
            if isinstance(p95, (int, float)):
                last_load_p95_ms = int(p95)
            if isinstance(rps, (int, float)):
                last_load_rps = float(rps)

        if last_security_vulns is None and (r_type == "security" or r_type == "suite"):
            if r_type == "security":
                weak = int(data.get("weak_or_missing", 0))
                findings = data.get("findings") or []
                last_security_vulns = weak + len(findings)
            else:
                sec = data.get("security") or {}
                last_security_vulns = int(sec.get("weak_or_missing", 0)) + len(sec.get("findings") or [])

    avg_response_time_ms = last_func_avg
    if avg_response_time_ms is None and last_load_p95_ms is not None:
        avg_response_time_ms = float(last_load_p95_ms)
    active_vulnerabilities = last_security_vulns if last_security_vulns is not None else 0

    if last_load_p95_ms is not None:
        if last_load_p95_ms <= _sla_p95_green_ms():
            sla_status = "green"
        elif last_load_p95_ms <= _sla_p95_yellow_ms():
            sla_status = "yellow"
        else:
            sla_status = "red"
    else:
        sla_status = "unknown"

    success_rate_pct = round(100.0 * passed_count / total_runs, 1) if total_runs else None

    return DashboardStats(
        total_runs=total_runs,
        success_rate_pct=success_rate_pct,
        avg_response_time_ms=avg_response_time_ms,
        active_vulnerabilities=active_vulnerabilities,
        last_load_p95_ms=last_load_p95_ms,
        last_load_rps=last_load_rps,
        sla_status=sla_status,
        runs_last_7_days=runs_last_7_days,
    )


@app.get("/api/dashboard/stats", response_model=DashboardStats)
def get_dashboard_stats(
    workspace_id: Optional[str] = None,
    email: str = Depends(get_current_user),
) -> DashboardStats:
    wid = resolve_workspace_for_user(workspace_id, email)
    reports_dir = workspaces.get_reports_dir(wid, email)
    return _compute_dashboard_stats(reports_dir)


def _build_trend_points(
    reports_dir: str,
    report_type_filter: Optional[str] = None,
    collection_filter: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Build trend points from report JSON files in reports_dir."""
    points: List[Dict[str, Any]] = []
    if not os.path.isdir(reports_dir):
        return points
    for fname in sorted(os.listdir(reports_dir)):
        if not fname.endswith(".json"):
            continue
        path = os.path.join(reports_dir, fname)
        try:
            data = perfeto.read_json(path)
        except Exception:
            continue
        if not isinstance(data, dict):
            continue
        r_type = str(data.get("type") or "run")
        if report_type_filter and report_type_filter != "all" and r_type != report_type_filter:
            continue
        started = str(data["started_at"]) if data.get("started_at") else None
        finished = str(data["finished_at"]) if data.get("finished_at") else None
        primary_collection: Optional[str] = None
        try:
            if r_type == "functional":
                results = data.get("results") or []
                if results:
                    name_path = str((results[0].get("name_path") or ""))
                    primary_collection = name_path.split("/", 1)[0] if name_path else None
            elif r_type == "load":
                by_request = data.get("by_request") or {}
                if by_request:
                    primary_collection = next(iter(by_request.keys()), "").split("/", 1)[0] or None
            elif r_type == "security":
                findings = data.get("findings") or []
                if findings:
                    name_path = str((findings[0].get("name_path") or ""))
                    primary_collection = name_path.split("/", 1)[0] if name_path else None
            elif r_type == "suite":
                api = data.get("api") or {}
                results = api.get("results") or []
                if results:
                    name_path = str((results[0].get("name_path") or ""))
                    primary_collection = name_path.split("/", 1)[0] if name_path else None
            elif r_type == "single":
                url = data.get("url") or ""
                primary_collection = (url[:80] + "…") if len(url) > 80 else (url if url else None)
        except Exception:
            primary_collection = None
        if isinstance(data.get("request"), dict):  # manual run with load or security tests
            primary_collection = str(data["request"].get("url") or "")[:80] or None
        if collection_filter and collection_filter != "all" and (primary_collection or "") != collection_filter:
            continue
        status_val: Optional[str] = None
        metrics: Dict[str, Any] = {}
        try:
            if r_type == "functional":
                failed = int(data.get("failed", 0))
                status_val = "passed" if failed == 0 else "failed"
                metrics["api_failed"] = failed
                if data.get("avg_ms") is not None:
                    metrics["api_avg_ms"] = data.get("avg_ms")
            elif r_type == "load":
                failed = int(data.get("failed", 0))
                status_val = "passed" if failed == 0 else "failed"
                metrics["load_p95_ms"] = data.get("p95_ms")
                metrics["load_rps"] = data.get("rps")
                metrics["load_failed"] = failed
            elif r_type == "security":
                weak = int(data.get("weak_or_missing", 0))
                status_val = "passed" if weak == 0 else "warning"
                metrics["security_weak"] = weak
            elif r_type == "suite":
                api_part = data.get("api") or {}
                load_part = data.get("load") or {}
                sec_part = data.get("security") or {}
                failed_total = int(api_part.get("failed", 0)) + int(load_part.get("failed", 0))
                weak_total = int(sec_part.get("weak_or_missing", 0))
                status_val = "failed" if failed_total > 0 else ("warning" if weak_total > 0 else "passed")
                metrics["api_failed"] = int(api_part.get("failed", 0))
                metrics["load_p95_ms"] = load_part.get("p95_ms")
                metrics["load_rps"] = load_part.get("rps")
                metrics["security_weak"] = weak_total
            elif r_type == "single":
                status_val = "passed" if data.get("ok") else "failed"
        except Exception:
            pass
        status_val = data.get("ui_status") or status_val
        points.append({
            "id": fname.rsplit(".", 1)[0],
            "filename": fname,
            "type": r_type,
            "started_at": started,
            "finished_at": finished,
            "collection": primary_collection,
            "status": status_val,
            "metrics": metrics,
            "quality_gate": None,
        })
    points.sort(key=lambda p: str(p.get("started_at") or ""))
    return points


def _compute_trend_regressions(points: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Detect regressions: P95 or failed count got worse compared to previous point."""
    regressions: List[Dict[str, Any]] = []
    for i in range(1, len(points)):
        prev = points[i - 1]
        curr = points[i]
        prev_metrics = prev.get("metrics") or {}
        curr_metrics = curr.get("metrics") or {}
        # Same type and collection for comparable regression
        if prev.get("type") != curr.get("type") or (prev.get("collection") or "") != (curr.get("collection") or ""):
            continue
        prev_p95 = prev_metrics.get("load_p95_ms")
        curr_p95 = curr_metrics.get("load_p95_ms")
        if isinstance(prev_p95, (int, float)) and isinstance(curr_p95, (int, float)):
            if curr_p95 > prev_p95:
                regressions.append({
                    "id": f"{curr.get('id', '')}-p95",
                    "metric": "load_p95_ms",
                    "previous": float(prev_p95),
                    "current": float(curr_p95),
                    "delta": float(curr_p95 - prev_p95),
                })
        prev_failed = prev_metrics.get("api_failed") or prev_metrics.get("load_failed")
        curr_failed = curr_metrics.get("api_failed") or curr_metrics.get("load_failed")
        if isinstance(prev_failed, (int, float)) and isinstance(curr_failed, (int, float)):
            if curr_failed > prev_failed:
                regressions.append({
                    "id": f"{curr.get('id', '')}-failed",
                    "metric": "failed",
                    "previous": float(prev_failed),
                    "current": float(curr_failed),
                    "delta": float(curr_failed - prev_failed),
                })
    return regressions


@app.get("/api/trends", response_model=TrendResponse)
def get_trends(
    workspace_id: Optional[str] = None,
    report_type: Optional[str] = Query(None, alias="report_type"),
    collection: Optional[str] = Query(None),
    email: str = Depends(get_current_user),
) -> TrendResponse:
    """Return trend points and regressions from workspace report history."""
    wid = resolve_workspace_for_user(workspace_id, email)
    reports_dir = workspaces.get_reports_dir(wid, email)
    points_raw = _build_trend_points(reports_dir, report_type_filter=report_type or "all", collection_filter=collection or "all")
    points = [TrendPoint(**p) for p in points_raw]
    regressions_raw = _compute_trend_regressions(points_raw)
    regressions = [TrendRegression(**r) for r in regressions_raw]
    p95_vals = [float(p["metrics"].get("load_p95_ms")) for p in points_raw if isinstance((p.get("metrics") or {}).get("load_p95_ms"), (int, float))]
    rps_vals = [float(p["metrics"].get("load_rps")) for p in points_raw if isinstance((p.get("metrics") or {}).get("load_rps"), (int, float))]
    summary = TrendSummary(
        total_points=len(points),
        regressions=len(regressions),
        avg_load_p95_ms=round(sum(p95_vals) / len(p95_vals), 1) if p95_vals else None,
        avg_load_rps=round(sum(rps_vals) / len(rps_vals), 1) if rps_vals else None,
    )
    return TrendResponse(points=points, regressions=regressions, summary=summary)


@app.get("/api/reports/{report_id}")
def get_report(
    report_id: str,
    workspace_id: Optional[str] = None,
    email: str = Depends(get_current_user),
) -> Dict[str, Any]:
    """Return full JSON contents of a single report by id (basename without .json). Stable URL for CI/PR comments."""
    data, _ = _get_report_data(report_id, workspace_id, email)
    return data


def _get_report_data(report_id: str, workspace_id: Optional[str], email: str) -> tuple[Dict[str, Any], str]:
    """Load report JSON and return (data, reports_dir_abs). Raises HTTPException if not found."""
    validate_report_id(report_id)
    wid = resolve_workspace_for_user(workspace_id, email)
    reports_dir = workspaces.get_reports_dir(wid, email)
    reports_dir_abs = os.path.abspath(os.path.realpath(reports_dir))
    filename = f"{report_id}.json"
    path = os.path.join(reports_dir_abs, filename)
    path = os.path.normpath(path)
    if not path.startswith(reports_dir_abs):
        raise HTTPException(status_code=400, detail="Invalid report id")
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="Report not found")
    try:
        data = perfeto.read_json(path)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to read report: {e}") from e
    return data, reports_dir_abs


def _report_gate(data: Dict[str, Any]) -> Dict[str, Any]:
    """Outcome of the quality gate of a saved run."""
    gate = data.get("quality_gate")
    if isinstance(gate, dict):
        return {"passed": bool(gate.get("passed", True)), "reasons": gate.get("reasons") or []}
    scores = data.get("scores") or {}
    return {"passed": scores.get("quality_gate") != "FAILED", "reasons": scores.get("failure_reasons") or []}


def _failed_results(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Requests that failed, in any test of a saved run."""
    if data.get("type") == "single":
        return [] if data.get("ok") else [data]
    tests = [data[k] for k in _suite_parts(data)] if data.get("type") == "suite" else [data]
    return [r for t in tests for r in (t.get("results") or []) if not r.get("ok")]


@app.get("/api/reports/{report_id}/summary")
def get_report_summary(
    report_id: str,
    workspace_id: Optional[str] = Query(None),
    base_url: Optional[str] = Query(None, description="Base URL for report_url (e.g. https://app.example.com)"),
    email: str = Depends(get_current_user),
) -> Dict[str, Any]:
    """Machine-readable CI summary: totals, checks, thresholds, top regressions, report_url."""
    data, _ = _get_report_data(report_id, workspace_id, email)
    rtype = data.get("type") or "run"
    is_suite = rtype == "suite"
    load = (data.get("load") if is_suite else data if rtype == "load" else None) or {}
    main = (data.get("api") or ({} if load else data.get("security")) or {}) if is_suite else data
    if rtype == "single":
        totals = {"count": 1, "passed": int(bool(data.get("ok"))), "failed": int(not data.get("ok"))}
    else:
        counted = {} if main is load else main
        totals = {k: counted.get(k) or 0 for k in ("count", "passed", "failed")}
    if load:  # requests of the API test and the load test together
        totals["count"] += load.get("samples") or 0
        totals["passed"] += load.get("ok") or 0
        totals["failed"] += load.get("failed") or 0
        totals["samples"] = load.get("samples") or 0
        totals["error_rate_pct"] = load.get("error_rate_pct")
        totals["rps"] = load.get("rps")
        totals["p95_ms"] = load.get("p95_ms")
        totals["p99_ms"] = load.get("p99_ms")
    checks = main.get("checks_summary") or {}
    thresholds = _report_gate(data)
    top_regressions: List[Dict[str, Any]] = []
    for r in _failed_results(data)[:20]:
        top_regressions.append({"name_path": r.get("name_path") or r.get("url"), "status": r.get("status"), "error": r.get("error")})
    report_url = None
    if base_url:
        report_url = f"{base_url.rstrip('/')}/reports?selected={report_id}"
    started_at = data.get("started_at")
    finished_at = data.get("finished_at")
    from_ts: Optional[int] = None
    to_ts: Optional[int] = None
    if started_at or finished_at:
        try:
            if started_at:
                dt_s = datetime.datetime.fromisoformat((started_at or "").replace("Z", "+00:00"))
                from_ts = int(dt_s.timestamp() * 1000)
            if finished_at:
                dt_f = datetime.datetime.fromisoformat((finished_at or "").replace("Z", "+00:00"))
                to_ts = int(dt_f.timestamp() * 1000)
            if from_ts and not to_ts:
                to_ts = from_ts
            if to_ts and not from_ts:
                from_ts = to_ts
        except Exception:
            pass
    correlation_dashboard_url: Optional[str] = None
    _correlation_tpl = os.environ.get("PERFETO_CORRELATION_DASHBOARD_URL", "").strip()
    if _correlation_tpl and from_ts is not None and to_ts is not None:
        correlation_dashboard_url = _correlation_tpl.replace("{report_id}", report_id or "").replace("{from_ts}", str(from_ts)).replace("{to_ts}", str(to_ts)).replace("{from}", str(from_ts)).replace("{to}", str(to_ts))
    return {
        "report_id": report_id,
        "type": rtype,
        "started_at": started_at,
        "finished_at": finished_at,
        "time_window_ts": {"from_ts": from_ts, "to_ts": to_ts} if (from_ts is not None or to_ts is not None) else None,
        "correlation_dashboard_url": correlation_dashboard_url,
        "totals": totals,
        "checks": checks,
        "thresholds": thresholds,
        "top_regressions": top_regressions[:10],
        "report_url": report_url,
        "passed": thresholds["passed"] and _report_status(data) != "failed" and (totals.get("failed") or 0) == 0,
    }


@app.get("/api/reports/{report_id}/junit.xml")
def get_report_junit(
    report_id: str,
    workspace_id: Optional[str] = Query(None),
    email: str = Depends(get_current_user),
) -> Response:
    """JUnit XML for CI test reporting (e.g. Jenkins, GitLab)."""
    data, _ = _get_report_data(report_id, workspace_id, email)
    rtype = data.get("type") or "run"
    tests = [(k, data[k]) for k in _suite_parts(data)] if rtype == "suite" else [(rtype, data)]
    results: List[Dict[str, Any]] = []
    for kind, t in tests:
        if kind == "load":
            for name_path, m in (t.get("by_request") or {}).items():
                failed_count = m.get("failed") or 0
                results.append({
                    "kind": kind, "name_path": name_path, "ok": failed_count == 0,
                    "error": f"failed={failed_count} samples={m.get('samples')}" if failed_count else None,
                })
        elif kind == "security":
            issues = [f for c in (t.get("advanced") or {}).values() for f in (c.get("findings") or [])]
            for f in t.get("findings") or []:
                errors = [f"{i.get('title')}: {i.get('detail')}" for i in issues if i.get("name_path") == f.get("name_path")]
                if f.get("error"):
                    errors.insert(0, str(f["error"]))
                results.append({"kind": kind, "name_path": f.get("name_path"), "ok": not errors, "error": "; ".join(errors)})
        elif kind == "single":
            results.append({"kind": kind, "url": t.get("url"), "ok": bool(t.get("ok")), "error": t.get("error")})
        else:
            results.extend({**r, "kind": kind} for r in t.get("results") or [])
    if data.get("quality_gate") or data.get("scores"):
        gate = _report_gate(data)
        results.append({"kind": "quality_gate", "name_path": "Quality gate", "ok": gate["passed"], "error": "; ".join(gate["reasons"])})
    total = len(results)
    failed = sum(1 for r in results if not r.get("ok"))
    import xml.etree.ElementTree as ET
    root = ET.Element("testsuites", name="Perfeto", tests=str(total), failures=str(failed), errors="0")
    suite = ET.SubElement(root, "testsuite", name=rtype or "run", tests=str(total), failures=str(failed), errors="0")
    for r in results:
        name = (r.get("name_path") or r.get("url") or "request").replace(" ", "_")[:200]
        tc = ET.SubElement(suite, "testcase", name=name, classname=r["kind"])
        if not r.get("ok"):
            err = ET.SubElement(tc, "failure", message=r.get("error") or "Failed")
            err.text = r.get("error") or str(r.get("assertions") or [])
    xml_str = ET.tostring(root, encoding="unicode", method="xml")
    return Response(content=f'<?xml version="1.0" encoding="UTF-8"?>\n{xml_str}', media_type="application/xml")


class ImportResponse(BaseModel):
    count: int
    collections: List[str]


class RenameGroupRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=256)


@app.post("/api/import-postman", response_model=ImportResponse)
async def import_postman(
    file: UploadFile = File(...),
    workspace_id: Optional[str] = Query(None),
    email: str = Depends(get_current_user),
) -> ImportResponse:
    """
    Import a Postman collection JSON file and persist it into the workspace's collection.
    """
    MAX_IMPORT_BYTES = 5 * 1024 * 1024  # 5 MB
    try:
        raw = await file.read()
        if len(raw) > MAX_IMPORT_BYTES:
            raise HTTPException(
                status_code=400,
                detail=f"File too large. Maximum size is {MAX_IMPORT_BYTES // (1024*1024)} MB.",
            )
        data = json.loads(raw.decode("utf-8"))
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail="Invalid JSON or file encoding.") from e

    wid = resolve_workspace_for_user(workspace_id, email)
    coll_file = workspaces.get_collection_file(wid, email)
    os.makedirs(os.path.dirname(coll_file), exist_ok=True)

    try:
        reqs = perfeto.parse_postman_collection(data)
        # An import replaces the imported collections, but not the ones built from them (smoke, regression, ...).
        old = _load_collection_json_optional(wid, email) or {}
        built = [str(n) for n in old.get("built_collections") or []]
        imported = {r.name_path for r in reqs}
        kept = [
            r for r in old.get("requests") or []
            if _collection_of(r) in built and r.get("name_path") not in imported
        ]
        perfeto.write_json(
            coll_file,
            {
                "imported_at": perfeto.now_iso(),
                "requests": [dataclasses.asdict(r) for r in reqs] + kept,
                "built_collections": built,
            },
        )
    except SystemExit as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to import collection: {e}") from e

    # Return simple summary
    groups: Dict[str, bool] = {}
    for r in reqs:
        name = (r.name_path.split("/", 1)[0] or "Default").strip()
        groups[name] = True

    return ImportResponse(count=len(reqs), collections=sorted(groups.keys()))


def _load_collection_json(workspace_id: str, email: str) -> Dict[str, Any]:
    """Load workspace collection JSON; raise HTTPException if missing or invalid."""
    coll_file = workspaces.get_collection_file(workspace_id, email)
    if not os.path.isfile(coll_file):
        raise HTTPException(status_code=404, detail="No collection in this workspace")
    try:
        return perfeto.read_json(coll_file)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to read collection: {e}") from e


def _collection_of(request: Dict[str, Any]) -> str:
    """Collection (first part of name_path) a stored request belongs to."""
    path = str(request.get("name_path") or "")
    return path.split("/", 1)[0].strip() if "/" in path else "Default"


def _load_collection_json_optional(workspace_id: str, email: str) -> Optional[Dict[str, Any]]:
    """Load workspace collection JSON if present; return None when file is missing (no 404)."""
    coll_file = workspaces.get_collection_file(workspace_id, email)
    if not os.path.isfile(coll_file):
        return None
    try:
        return perfeto.read_json(coll_file)
    except Exception:
        return None


@app.patch("/api/collections/groups/{group_name}")
def rename_collection_group(
    group_name: str,
    body: RenameGroupRequest,
    workspace_id: Optional[str] = None,
    email: str = Depends(get_current_user),
) -> Dict[str, Any]:
    """Rename a collection group (first segment of name_path) for all requests in that group."""
    validate_safe_name(group_name, "group_name")
    wid = resolve_workspace_for_user(workspace_id, email)
    data = _load_collection_json(wid, email)
    requests = data.get("requests") or []
    new_name = (body.name or "").strip()
    if not new_name:
        raise HTTPException(status_code=400, detail="New name is required")
    validate_safe_name(new_name, "name")

    updated = 0
    for r in requests:
        np = (r.get("name_path") or "").strip()
        if np == group_name or np.startswith(group_name + "/"):
            r["name_path"] = new_name + np[len(group_name) :] if np.startswith(group_name + "/") else new_name
            updated += 1

    if updated == 0:
        raise HTTPException(status_code=404, detail=f"Group not found: {group_name}")
    if group_name in (data.get("built_collections") or []):
        data["built_collections"] = [new_name if n == group_name else n for n in data["built_collections"]]

    try:
        perfeto.write_json(workspaces.get_collection_file(wid, email), data)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save collection: {e}") from e
    return {"renamed": group_name, "to": new_name, "updated_requests": updated}


@app.delete("/api/collections/groups/{group_name}")
def delete_collection_group(
    group_name: str,
    workspace_id: Optional[str] = None,
    email: str = Depends(get_current_user),
) -> Dict[str, Any]:
    """Remove all requests belonging to the given collection group."""
    validate_safe_name(group_name, "group_name")
    wid = resolve_workspace_for_user(workspace_id, email)
    data = _load_collection_json(wid, email)
    requests = data.get("requests") or []
    prefix = group_name + "/"
    kept = [r for r in requests if (r.get("name_path") or "") != group_name and not (r.get("name_path") or "").startswith(prefix)]
    removed = len(requests) - len(kept)
    if removed == 0:
        raise HTTPException(status_code=404, detail=f"Group not found: {group_name}")

    data["requests"] = kept
    if data.get("built_collections"):
        data["built_collections"] = [n for n in data["built_collections"] if n != group_name]
    try:
        perfeto.write_json(workspaces.get_collection_file(wid, email), data)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save collection: {e}") from e
    return {"deleted": group_name, "removed_requests": removed}


@app.post("/api/collections/groups")
def build_collection(
    body: BuildCollectionRequest,
    workspace_id: Optional[str] = None,
    email: str = Depends(get_current_user),
) -> Dict[str, Any]:
    """Copy requests of existing collections into a collection such as "Smoke". The originals stay as they are."""
    name = body.name.strip()
    if not name or "/" in name:
        raise HTTPException(status_code=400, detail="Enter a collection name without a slash (/).")
    validate_safe_name(name, "name")
    wid = resolve_workspace_for_user(workspace_id, email)
    data = _load_collection_json(wid, email)
    requests = data.get("requests") or []

    groups = {_collection_of(r) for r in requests}
    if body.add_to_existing:
        if name not in groups:
            raise HTTPException(status_code=404, detail=f"Collection not found: {name}")
    elif name.lower() in {g.lower() for g in groups}:
        raise HTTPException(status_code=409, detail=f"A collection named {name} already exists.")

    by_path = {str(r.get("name_path") or "").strip(): r for r in requests}
    wanted = list(dict.fromkeys(p.strip() for p in body.name_paths))
    if any(p not in by_path for p in wanted):
        raise HTTPException(status_code=400, detail="Some of the selected requests no longer exist. Refresh the page and select them again.")

    added = 0
    for path in wanted:
        # The original path is kept, so requests of different collections cannot clash and their origin stays visible.
        origin = by_path[path].get("copied_from") or path
        target = f"{name}/{origin}"
        if target in by_path or _collection_of(by_path[path]) == name:
            continue
        new_request = {**copy.deepcopy(by_path[path]), "name_path": target, "copied_from": origin}
        requests.append(new_request)
        by_path[target] = new_request
        added += 1

    data["requests"] = requests
    if not body.add_to_existing:
        data["built_collections"] = [*(data.get("built_collections") or []), name]
    if added:
        try:
            perfeto.write_json(workspaces.get_collection_file(wid, email), data)
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Failed to save collection: {e}") from e
    return {"name": name, "added": added, "skipped": len(wanted) - added}


# --------------- Request CRUD (single API in collection) ---------------

@app.get("/api/collections/request", response_model=RequestDetail)
def get_request(
    name_path: str,
    workspace_id: Optional[str] = None,
    email: str = Depends(get_current_user),
) -> RequestDetail:
    """Get a single request by name_path for editing."""
    import urllib.parse

    validate_safe_name(name_path, "name_path")
    wid = resolve_workspace_for_user(workspace_id, email)
    data = _load_collection_json(wid, email)
    requests_list = data.get("requests") or []
    decoded = urllib.parse.unquote(name_path)
    for r in requests_list:
        if (r.get("name_path") or "") == decoded:
            return RequestDetail(
                name_path=r.get("name_path") or "",
                method=r.get("method") or "GET",
                url=r.get("url") or "",
                headers=dict(r.get("headers") or {}),
                body=r.get("body"),
            )
    raise HTTPException(status_code=404, detail="Request not found")


@app.post("/api/collections/requests", response_model=RequestDetail)
def create_request(
    body: CreateRequestRequest,
    workspace_id: Optional[str] = None,
    email: str = Depends(get_current_user),
) -> RequestDetail:
    """Add a new API request to a collection group."""
    wid = resolve_workspace_for_user(workspace_id, email)
    data = _load_collection_json(wid, email)
    requests_list = data.get("requests") or []
    group = (body.group_name or "").strip()
    name = (body.name or "Request").strip() or "Request"
    if not group:
        raise HTTPException(status_code=400, detail="group_name is required")
    validate_safe_name(group, "group_name")
    validate_safe_name(name, "name")
    name_path = f"{group}/{name}"
    # avoid duplicate name_path
    if any((r.get("name_path") or "") == name_path for r in requests_list):
        raise HTTPException(status_code=409, detail=f"Request already exists: {name_path}")

    method = (body.method or "GET").upper()
    if method not in ("GET", "POST", "PUT", "PATCH", "DELETE"):
        method = "GET"
    new_req: Dict[str, Any] = {
        "name_path": name_path,
        "method": method,
        "url": (body.url or "").strip(),
        "headers": dict(body.headers) if body.headers else {},
        "body": body.body if body.body else None,
    }
    requests_list.append(new_req)
    data["requests"] = requests_list
    try:
        perfeto.write_json(workspaces.get_collection_file(wid, email), data)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save collection: {e}") from e
    return RequestDetail(
        name_path=new_req["name_path"],
        method=new_req["method"],
        url=new_req["url"],
        headers=new_req["headers"],
        body=new_req.get("body"),
    )


@app.patch("/api/collections/requests", response_model=RequestDetail)
def update_request(
    body: UpdateRequestRequest,
    workspace_id: Optional[str] = None,
    email: str = Depends(get_current_user),
) -> RequestDetail:
    """Update an existing request by name_path."""
    wid = resolve_workspace_for_user(workspace_id, email)
    data = _load_collection_json(wid, email)
    requests_list = data.get("requests") or []
    name_path = (body.name_path or "").strip()
    if not name_path:
        raise HTTPException(status_code=400, detail="name_path is required")
    validate_safe_name(name_path, "name_path")

    for r in requests_list:
        if (r.get("name_path") or "") == name_path:
            if body.method is not None:
                m = (body.method or "GET").upper()
                r["method"] = m if m in ("GET", "POST", "PUT", "PATCH", "DELETE") else r.get("method", "GET")
            if body.url is not None:
                r["url"] = body.url
            if body.headers is not None:
                r["headers"] = dict(body.headers)
            if body.body is not None:
                r["body"] = body.body
            try:
                perfeto.write_json(workspaces.get_collection_file(wid, email), data)
            except Exception as e:
                raise HTTPException(status_code=500, detail=f"Failed to save collection: {e}") from e
            return RequestDetail(
                name_path=r.get("name_path") or "",
                method=r.get("method") or "GET",
                url=r.get("url") or "",
                headers=dict(r.get("headers") or {}),
                body=r.get("body"),
            )
    raise HTTPException(status_code=404, detail="Request not found")


@app.delete("/api/collections/requests")
def delete_request(
    name_path: str,
    workspace_id: Optional[str] = None,
    email: str = Depends(get_current_user),
) -> Dict[str, Any]:
    """Remove a single request by name_path."""
    import urllib.parse

    validate_safe_name(name_path, "name_path")
    wid = resolve_workspace_for_user(workspace_id, email)
    data = _load_collection_json(wid, email)
    requests_list = data.get("requests") or []
    decoded = urllib.parse.unquote(name_path)
    kept = [r for r in requests_list if (r.get("name_path") or "") != decoded]
    if len(kept) == len(requests_list):
        raise HTTPException(status_code=404, detail="Request not found")
    data["requests"] = kept
    try:
        perfeto.write_json(workspaces.get_collection_file(wid, email), data)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save collection: {e}") from e
    return {"deleted": decoded}



