#!/usr/bin/env python3
"""
Perfeto private load agent. Polls control plane for jobs, runs tests locally (can reach
internal endpoints), pushes results back. Start with PERFETO_AGENT_TOKEN and PERFETO_CONTROL_PLANE_URL.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional

# Add project root so perfeto is importable
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import perfeto
from perfeto.postman import RequestDef


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def _request(
    method: str,
    url: str,
    token: Optional[str] = None,
    json_body: Optional[Dict[str, Any]] = None,
    timeout: int = 60,
) -> tuple[int, Any]:
    req = urllib.request.Request(url, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    data = json.dumps(json_body).encode("utf-8") if json_body else None
    if data:
        req.data = data
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8")) if r.length else None
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8") if e.fp else ""
        try:
            return e.code, json.loads(body) if body else None
        except Exception:
            return e.code, None
    except Exception as e:
        return -1, str(e)


def _select_requests(
    all_reqs: List[RequestDef],
    collection_name: Optional[str],
) -> List[RequestDef]:
    if not (collection_name or "").strip():
        return all_reqs
    cn = (collection_name or "").strip()

    def in_collection(r: RequestDef) -> bool:
        np = r.name_path or ""
        if np == cn or np.startswith(cn + "/"):
            return True
        if cn == "Default" and "/" not in np:
            return True
        return False

    out = [r for r in all_reqs if in_collection(r)]
    return out if out else all_reqs


def run_job_locally(
    payload: Dict[str, Any],
    coll_path: str,
    env_path: str,
    collection_checks: List[Dict[str, Any]],
) -> tuple[Dict[str, Any], str]:
    """Execute job (RunRequest-like payload) using perfeto. Returns (result_payload, ui_status)."""
    scope = payload.get("scope") or "collection"
    mode = payload.get("mode") or "load"
    timeout_s = int(payload.get("timeout") or 30)
    vus = int(payload.get("vus") or 5)
    duration = int(payload.get("duration") or 30)
    ramp_up_s = int(payload.get("ramp_up_s") or 0)
    collection_name = payload.get("collection_name")
    environment = payload.get("environment")
    stages = payload.get("stages")
    think_time_ms = payload.get("think_time_ms")
    think_time_min_ms = payload.get("think_time_min_ms")
    think_time_max_ms = payload.get("think_time_max_ms")
    weights = payload.get("weights")

    if scope == "single":
        method = (payload.get("method") or "GET").upper()
        url = str(payload.get("url") or "")
        res = perfeto.http_request(method, url, {}, None, timeout_s)
        status = "passed" if res.ok else "failed"
        out = {
            "type": "single",
            "started_at": perfeto.now_iso(),
            "finished_at": perfeto.now_iso(),
            "url": url,
            "method": method,
            "ok": res.ok,
            "status": res.status,
            "elapsed_ms": res.elapsed_ms,
            "error": res.error,
            "headers": res.headers,
            "body_preview": (res.body_text or "")[:4000],
        }
        return out, status

    all_reqs, env, _ = perfeto.load_project_collection_env(
        collection_file=coll_path,
        env_file=env_path,
    )
    all_reqs = _select_requests(all_reqs, collection_name)
    if not all_reqs:
        return {"type": "functional", "error": "No requests in collection", "count": 0, "passed": 0, "failed": 0}, "failed"

    api: Optional[Dict[str, Any]] = None
    load: Optional[Dict[str, Any]] = None
    sec: Optional[Dict[str, Any]] = None

    if mode in ("api", "api+load", "api+security", "api+load+security", "load+security", "security"):
        api = perfeto.run_functional(all_reqs, env, timeout_s, collection_checks=collection_checks)
    if mode in ("load", "api+load", "load+security", "api+load+security"):
        load = perfeto.run_load(
            all_reqs,
            env,
            timeout_s,
            vus,
            duration,
            ramp_up_s=ramp_up_s,
            stages=stages,
            think_time_ms=think_time_ms,
            think_time_min_ms=think_time_min_ms,
            think_time_max_ms=think_time_max_ms,
            weights=weights,
        )
    if mode in ("security", "api+security", "load+security", "api+load+security"):
        if api is None:
            api = perfeto.run_functional(all_reqs, env, timeout_s, collection_checks=collection_checks)
        sec = perfeto.security_scan_from_results(api)

    if mode == "api":
        api["scores"] = perfeto.compute_scores(api)
        status = "passed" if int(api.get("failed", 0)) == 0 else "failed"
        return api, status
    if mode == "load":
        load["scores"] = perfeto.compute_scores(load)
        status = "passed" if int(load.get("failed", 0)) == 0 else "failed"
        return load, status
    if mode == "security":
        sec["scores"] = perfeto.compute_scores(sec)
        status = "warning" if int(sec.get("weak_or_missing", 0)) > 0 else "passed"
        return sec, status

    # Suite
    combined: Dict[str, Any] = {"type": "suite", "started_at": None, "finished_at": perfeto.now_iso()}
    if api:
        combined["api"] = api
        combined["started_at"] = api.get("started_at")
    if load:
        combined["load"] = load
        if not combined.get("started_at"):
            combined["started_at"] = load.get("started_at")
    if sec:
        combined["security"] = sec
        if not combined.get("started_at"):
            combined["started_at"] = sec.get("started_at")
    failed = int(api.get("failed", 0) if api else 0) + int(load.get("failed", 0) if load else 0)
    status = "passed" if failed == 0 else "failed"
    combined["scores"] = perfeto.compute_scores(combined)
    return combined, status


def main() -> None:
    token = _env("PERFETO_AGENT_TOKEN")
    base = _env("PERFETO_CONTROL_PLANE_URL", "http://localhost:8000").rstrip("/")
    poll_interval = int(_env("PERFETO_AGENT_POLL_INTERVAL", "10"))
    max_concurrent = int(_env("PERFETO_AGENT_MAX_CONCURRENT", "1"))

    if not token:
        print("PERFETO_AGENT_TOKEN is required", file=sys.stderr)
        sys.exit(1)

    while True:
        try:
            code, data = _request("POST", f"{base}/api/agents/claim", token=token, json_body={"max_concurrent": max_concurrent})
            if code != 200 or not data or not data.get("job_id"):
                time.sleep(poll_interval)
                continue

            job_id = data["job_id"]
            payload = data.get("payload") or {}
            workspace_id = data.get("workspace_id", "")

            # Fetch collection and env for this workspace
            code2, files_data = _request("GET", f"{base}/api/agents/workspace/files", token=token)
            if code2 != 200 or not files_data:
                _request("POST", f"{base}/api/agents/jobs/{job_id}/result", token=token, json_body={
                    "payload": {"type": "load", "error": "Failed to fetch workspace files"},
                    "ui_status": "failed",
                })
                continue

            collection = files_data.get("collection") or {}
            env = files_data.get("env") or {}
            with tempfile.TemporaryDirectory(prefix="perfeto_agent_") as tmp:
                coll_path = os.path.join(tmp, "collection.json")
                env_path = os.path.join(tmp, "env.json")
                with open(coll_path, "w", encoding="utf-8") as f:
                    json.dump(collection, f, indent=2)
                with open(env_path, "w", encoding="utf-8") as f:
                    json.dump(env, f, indent=2)
                collection_checks = collection.get("checks") if isinstance(collection.get("checks"), list) else []
                try:
                    result_payload, ui_status = run_job_locally(payload, coll_path, env_path, collection_checks)
                except Exception as e:
                    result_payload = {"type": "load", "error": str(e), "failed": 1}
                    ui_status = "failed"

            _request("POST", f"{base}/api/agents/jobs/{job_id}/result", token=token, json_body={
                "payload": result_payload,
                "ui_status": ui_status,
            }, timeout=120)
        except KeyboardInterrupt:
            break
        except Exception as e:
            print(f"Agent error: {e}", file=sys.stderr)
            time.sleep(poll_interval)


if __name__ == "__main__":
    main()
