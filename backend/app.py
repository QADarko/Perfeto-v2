from __future__ import annotations

import os
import re
from typing import Any, Dict, List, Literal, Optional

from fastapi import Body, Depends, FastAPI, HTTPException, UploadFile, File, Request, Response, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel, Field, HttpUrl

import perfeto
import json
import dataclasses

from backend import auth, db as backend_db, workspaces

# Safe report id: alphanumeric, underscore, hyphen only (no path traversal)
REPORT_ID_PATTERN = re.compile(r"^[a-zA-Z0-9_.-]+$")
# Group/name_path: no ".." or absolute path segments
UNSAFE_PATH_RE = re.compile(r"\.\.|/\.\.|\\\\|[\x00-\x1f]")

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
    timeout: int = Field(perfeto.DEFAULT_TIMEOUT_S, ge=1, le=300)  # 1–300 s
    vus: Optional[int] = Field(None, ge=1, le=perfeto.MAX_VUS_CAP)
    duration: Optional[int] = Field(None, ge=1, le=600)  # 1–600 s (10 min cap)


class RunResponse(BaseModel):
    ui_status: Literal["passed", "failed", "warning"]
    payload: Dict[str, Any]


class RequestSummary(BaseModel):
    name_path: str
    method: str
    url: str


class RequestDetail(BaseModel):
    """Full request for editing: name_path, method, url, headers, body."""
    name_path: str
    method: str
    url: str
    headers: Dict[str, str] = {}
    body: Optional[str] = None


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


class WorkspaceItem(BaseModel):
    id: str
    name: str


class CreateWorkspaceRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)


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
    email = auth.decode_token(token)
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


@app.post("/api/register")
def register(req: RegisterRequest, request: Request) -> Dict[str, Any]:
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
    return MeResponse(email=email)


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


@app.post("/api/run", response_model=RunResponse)
def run_tests(req: RunRequest, email: str = Depends(get_current_user)) -> RunResponse:
    """
    High-level run endpoint used by the UI.

    - scope="single": quick ad‑hoc request using the provided URL
    - scope="collection": operates on the imported Perfeto collection
      according to the selected mode (functional/load/suite)
    """
    try:
        if req.scope == "single":
            if not req.url:
                raise HTTPException(status_code=400, detail="url is required when scope is 'single'")
            method = (req.method or "GET").upper()
            result = perfeto.http_request(
                method=method,
                url=str(req.url),
                headers={},
                body=None,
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
                "body_preview": result.body_text[:4000] if result.body_text else "",
            }
            workspace_id = resolve_workspace_for_user(req.workspace_id, email)
            reports_dir = workspaces.get_reports_dir(workspace_id, email)
            json_path, html_path = perfeto.save_run_and_report(payload, "single", workspace_id, reports_dir)
            targets = str(req.url)[:500] if req.url else None
            audit_params = json.dumps({"timeout": req.timeout})
            backend_db.run_insert(workspace_id, email, "single", started_at, finished_at, json_path, html_path, ui_status, targets=targets, params=audit_params)
            return RunResponse(ui_status=ui_status, payload=payload)

        # Collection‑based flows use the existing Perfeto runners.
        workspace_id = resolve_workspace_for_user(req.workspace_id, email)
        cap_vus = _cap_vus()
        cap_dur = _cap_duration()
        cap_time = _cap_timeout()
        if req.vus is not None and req.vus > cap_vus:
            raise HTTPException(
                status_code=400,
                detail=f"vus cannot exceed {cap_vus} (safety cap)",
            )
        coll_file = workspaces.get_collection_file(workspace_id, email)
        env_file = workspaces.get_env_file(workspace_id, email)
        all_reqs, env = perfeto.load_project_collection_env(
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
        vus = min(req.vus or 5, cap_vus)
        duration = min(req.duration or 30, cap_dur)
        timeout_s = min(req.timeout, cap_time)
        # Audit: who, targets, params (for audit trail)
        targets = (req.collection_name or "").strip() if req.scope == "collection" else (str(req.url)[:500] if req.url else None)
        audit_params = json.dumps({"mode": req.mode, "vus": vus, "duration": duration, "timeout": timeout_s})

        api: Optional[Dict[str, Any]] = None
        load: Optional[Dict[str, Any]] = None
        sec: Optional[Dict[str, Any]] = None

        if req.mode in ("api", "api+load", "api+security", "api+load+security", "load+security", "security"):
            api = perfeto.run_functional(all_reqs, env, timeout_s)
        if req.mode in ("load", "api+load", "load+security", "api+load+security"):
            load = perfeto.run_load(all_reqs, env, timeout_s, vus, duration)
        if req.mode in ("security", "api+security", "load+security", "api+load+security"):
            if api is None:
                api = perfeto.run_functional(all_reqs, env, timeout_s)
            sec = perfeto.security_scan_from_results(api)

        # Map modes to payloads / status.
        reports_dir = workspaces.get_reports_dir(workspace_id, email)
        if req.mode == "api":
            assert api is not None
            api["scores"] = perfeto.compute_scores(api)
            json_path, html_path = perfeto.save_run_and_report(api, "api", workspace_id, reports_dir)
            ui_status = "passed" if int(api.get("failed", 0)) == 0 else "failed"
            backend_db.run_insert(workspace_id, email, "api", api.get("started_at"), api.get("finished_at"), json_path, html_path, ui_status, targets=targets, params=audit_params)
            return RunResponse(ui_status=ui_status, payload=api)

        if req.mode == "load":
            assert load is not None
            load["scores"] = perfeto.compute_scores(load)
            json_path, html_path = perfeto.save_run_and_report(load, "load", workspace_id, reports_dir)
            ui_status = "passed" if int(load.get("failed", 0)) == 0 else "failed"
            backend_db.run_insert(workspace_id, email, "load", load.get("started_at"), load.get("finished_at"), json_path, html_path, ui_status, targets=targets, params=audit_params)
            return RunResponse(ui_status=ui_status, payload=load)

        if req.mode == "security":
            assert sec is not None
            sec["scores"] = perfeto.compute_scores(sec)
            json_path, html_path = perfeto.save_run_and_report(sec, "security", workspace_id, reports_dir)
            weak = int(sec.get("weak_or_missing", 0))
            ui_status = "passed" if weak == 0 else "warning"
            backend_db.run_insert(workspace_id, email, "security", sec.get("started_at"), sec.get("finished_at"), json_path, html_path, ui_status, targets=targets, params=audit_params)
            return RunResponse(ui_status=ui_status, payload=sec)

        # Combined modes share a suite-like structure.
        combined: Dict[str, Any] = {"type": "suite", "started_at": None, "finished_at": perfeto.now_iso()}
        if api is not None:
            combined["api"] = api
            combined["started_at"] = api.get("started_at", combined["started_at"])
        if load is not None:
            combined["load"] = load
            if combined.get("started_at") is None:
                combined["started_at"] = load.get("started_at")
        if sec is not None:
            combined["security"] = sec
            if combined.get("started_at") is None:
                combined["started_at"] = sec.get("started_at")

        failed_total = 0
        if api is not None:
            failed_total += int(api.get("failed", 0))
        if load is not None:
            failed_total += int(load.get("failed", 0))
        weak_total = int(sec.get("weak_or_missing", 0)) if sec is not None else 0

        ui_status: Literal["passed", "failed", "warning"]
        if failed_total > 0:
            ui_status = "failed"
        elif weak_total > 0:
            ui_status = "warning"
        else:
            ui_status = "passed"

        combined["scores"] = perfeto.compute_scores(combined)
        json_path, html_path = perfeto.save_run_and_report(combined, "suite", workspace_id, reports_dir)
        backend_db.run_insert(workspace_id, email, "suite", combined.get("started_at"), combined.get("finished_at"), json_path, html_path, ui_status, targets=targets, params=audit_params)
        return RunResponse(ui_status=ui_status, payload=combined)

    except SystemExit as e:
        # perfeto.die() raises SystemExit; surface as 400 for the UI
        raise HTTPException(status_code=400, detail=str(e)) from e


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
            RequestSummary(name_path=np, method=r.get("method") or "GET", url=r.get("url") or "")
        )

    out: List[CollectionSummary] = []
    for name, items in sorted(grouped.items(), key=lambda kv: kv[0].lower()):
        out.append(CollectionSummary(name=name, requests=items))
    return out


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

        r_type = str(data.get("type") or "run")
        started = data.get("started_at")
        finished = data.get("finished_at")

        primary_collection: Optional[str] = None
        try:
            if r_type == "functional":
                results = data.get("results") or []
                if results:
                    first = results[0]
                    name_path = str(first.get("name_path") or "")
                    primary_collection = name_path.split("/", 1)[0] if name_path else None
            elif r_type == "load":
                by_request = data.get("by_request") or {}
                if by_request:
                    first_key = next(iter(by_request.keys()), "")
                    primary_collection = first_key.split("/", 1)[0] if first_key else None
            elif r_type == "security":
                findings = data.get("findings") or []
                if findings:
                    name_path = str(findings[0].get("name_path") or "")
                    primary_collection = name_path.split("/", 1)[0] if name_path else None
            elif r_type == "suite":
                api = data.get("api") or {}
                results = api.get("results") or []
                if results:
                    first = results[0]
                    name_path = str(first.get("name_path") or "")
                    primary_collection = name_path.split("/", 1)[0] if name_path else None
            elif r_type == "single":
                url = data.get("url") or ""
                primary_collection = (url[:80] + "…") if len(url) > 80 else url if url else None
        except Exception:
            primary_collection = None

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
                failed_total = 0
                weak_total = 0
                for key in ("api", "load"):
                    part = data.get(key) or {}
                    failed_total += int(part.get("failed", 0))
                sec = data.get("security") or {}
                weak_total = int(sec.get("weak_or_missing", 0))
                if failed_total > 0:
                    status_val = "failed"
                elif weak_total > 0:
                    status_val = "warning"
                else:
                    status_val = "passed"
            elif r_type == "single":
                status_val = "passed" if data.get("ok") else "failed"
        except Exception:
            status_val = None

        summaries.append(
            ReportSummary(
                id=fname.rsplit(".", 1)[0],
                filename=fname,
                type=r_type,
                started_at=started,
                finished_at=finished,
                primary_collection=primary_collection,
                status=status_val,
            )
        )

    # Sort newest first by started_at when available
    summaries.sort(key=lambda r: (r.started_at or ""), reverse=True)
    return summaries


@app.get("/api/reports/{report_id}")
def get_report(
    report_id: str,
    workspace_id: Optional[str] = None,
    email: str = Depends(get_current_user),
) -> Dict[str, Any]:
    """Return full JSON contents of a single report by id (basename without .json)."""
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
    return data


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
        perfeto.write_json(
            coll_file,
            {"imported_at": perfeto.now_iso(), "requests": [dataclasses.asdict(r) for r in reqs]},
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
    try:
        perfeto.write_json(workspaces.get_collection_file(wid, email), data)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save collection: {e}") from e
    return {"deleted": group_name, "removed_requests": removed}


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



