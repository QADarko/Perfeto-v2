from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from fastapi import Depends, FastAPI, HTTPException, UploadFile, File, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel, HttpUrl

import perfeto
import json
import dataclasses

from backend import auth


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
    url: Optional[HttpUrl] = None
    method: Optional[str] = None
    timeout: int = perfeto.DEFAULT_TIMEOUT_S
    vus: Optional[int] = None
    duration: Optional[int] = None


class RunResponse(BaseModel):
    ui_status: Literal["passed", "failed", "warning"]
    payload: Dict[str, Any]


class RequestSummary(BaseModel):
    name_path: str
    method: str
    url: str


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


class RegisterRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class MeResponse(BaseModel):
    email: str


security = HTTPBearer(auto_error=False)


def get_current_user(
    creds: Optional[HTTPAuthorizationCredentials] = Depends(security),
) -> str:
    if not creds:
        raise HTTPException(status_code=401, detail="Not authenticated")
    email = auth.decode_token(creds.credentials)
    if not email:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    if not auth.get_user_by_email(email):
        raise HTTPException(status_code=401, detail="User not found")
    return email


app = FastAPI(title="Perfeto API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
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


@app.post("/api/login", response_model=TokenResponse)
def login(request: Request, form: OAuth2PasswordRequestForm = Depends()) -> TokenResponse:
    auth.check_rate_limit(request, form.username)
    user = auth.authenticate_user(form.username, form.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid email or password")
    return TokenResponse(access_token=auth.create_access_token(user["email"]))


@app.get("/api/me", response_model=MeResponse)
def me(email: str = Depends(get_current_user)) -> MeResponse:
    return MeResponse(email=email)


@app.post("/api/run", response_model=RunResponse)
def run_tests(req: RunRequest, _: str = Depends(get_current_user)) -> RunResponse:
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
            payload: Dict[str, Any] = {
                "type": "single",
                "url": str(req.url),
                "ok": result.ok,
                "status": result.status,
                "elapsed_ms": result.elapsed_ms,
                "error": result.error,
                "headers": result.headers,
                "body_preview": result.body_text[:4000] if result.body_text else "",
            }
            return RunResponse(ui_status=ui_status, payload=payload)

        # Collection‑based flows use the existing Perfeto runners.
        all_reqs, env = perfeto.load_project_collection_env()
        vus = req.vus or 5
        duration = req.duration or 30

        api: Optional[Dict[str, Any]] = None
        load: Optional[Dict[str, Any]] = None
        sec: Optional[Dict[str, Any]] = None

        if req.mode in ("api", "api+load", "api+security", "api+load+security", "load+security", "security"):
            api = perfeto.run_functional(all_reqs, env, req.timeout)
        if req.mode in ("load", "api+load", "load+security", "api+load+security"):
            load = perfeto.run_load(all_reqs, env, req.timeout, vus, duration)
        if req.mode in ("security", "api+security", "load+security", "api+load+security"):
            if api is None:
                api = perfeto.run_functional(all_reqs, env, req.timeout)
            sec = perfeto.security_scan_from_results(api)

        # Map modes to payloads / status.
        if req.mode == "api":
            assert api is not None
            # persist report for history
            perfeto.save_run_and_report(api, "api")
            ui_status = "passed" if int(api.get("failed", 0)) == 0 else "failed"
            return RunResponse(ui_status=ui_status, payload=api)

        if req.mode == "load":
            assert load is not None
            perfeto.save_run_and_report(load, "load")
            ui_status = "passed" if int(load.get("failed", 0)) == 0 else "failed"
            return RunResponse(ui_status=ui_status, payload=load)

        if req.mode == "security":
            assert sec is not None
            perfeto.save_run_and_report(sec, "security")
            weak = int(sec.get("weak_or_missing", 0))
            ui_status = "passed" if weak == 0 else "warning"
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

        # save combined suite-like report
        perfeto.save_run_and_report(combined, "suite")
        return RunResponse(ui_status=ui_status, payload=combined)

    except SystemExit as e:
        # perfeto.die() raises SystemExit; surface as 400 for the UI
        raise HTTPException(status_code=400, detail=str(e)) from e


@app.get("/api/collections", response_model=List[CollectionSummary])
def list_collections(_: str = Depends(get_current_user)) -> List[CollectionSummary]:
    """Return grouped collection requests based on the imported Postman collection."""
    try:
        reqs, _env = perfeto.load_project_collection_env()
    except SystemExit as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    grouped: Dict[str, List[RequestSummary]] = {}
    for r in reqs:
        group = (r.name_path.split("/", 1)[0] or "Default").strip()
        grouped.setdefault(group, []).append(
            RequestSummary(name_path=r.name_path, method=r.method, url=r.url)
        )

    out: List[CollectionSummary] = []
    for name, items in sorted(grouped.items(), key=lambda kv: kv[0].lower()):
        out.append(CollectionSummary(name=name, requests=items))
    return out


@app.get("/api/reports", response_model=List[ReportSummary])
def list_reports(_: str = Depends(get_current_user)) -> List[ReportSummary]:
    """List historical reports from the reports directory."""
    summaries: List[ReportSummary] = []
    import os

    if not os.path.isdir(perfeto.REPORTS_DIR):
        return []

    for fname in sorted(os.listdir(perfeto.REPORTS_DIR)):
        if not fname.endswith(".json"):
            continue
        path = os.path.join(perfeto.REPORTS_DIR, fname)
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
            elif r_type == "suite":
                api = data.get("api") or {}
                results = api.get("results") or []
                if results:
                    first = results[0]
                    name_path = str(first.get("name_path") or "")
                    primary_collection = name_path.split("/", 1)[0] if name_path else None
        except Exception:
            primary_collection = None

        summaries.append(
            ReportSummary(
                id=fname.rsplit(".", 1)[0],
                filename=fname,
                type=r_type,
                started_at=started,
                finished_at=finished,
                primary_collection=primary_collection,
            )
        )

    # Sort newest first by started_at when available
    summaries.sort(key=lambda r: (r.started_at or ""), reverse=True)
    return summaries


@app.get("/api/reports/{report_id}")
def get_report(report_id: str, _: str = Depends(get_current_user)) -> Dict[str, Any]:
    """Return full JSON contents of a single report by id (basename without .json)."""
    import os

    filename = f"{report_id}.json"
    path = os.path.join(perfeto.REPORTS_DIR, filename)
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


@app.post("/api/import-postman", response_model=ImportResponse)
async def import_postman(file: UploadFile = File(...), _: str = Depends(get_current_user)) -> ImportResponse:
    """
    Import a Postman collection JSON file and persist it into Perfeto's .perfeto/collection.json.
    """
    try:
        raw = await file.read()
        data = json.loads(raw.decode("utf-8"))
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid JSON: {e}") from e

    try:
        reqs = perfeto.parse_postman_collection(data)
        perfeto.write_json(
            perfeto.COLLECTION_FILE,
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



