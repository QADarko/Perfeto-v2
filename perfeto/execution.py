"""Run the selected test types (API, load, security) for a list of requests and combine the outcome."""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from perfeto import http
from perfeto.metrics import compute_scores
from perfeto.postman import RequestDef
from perfeto.probes import run_advanced_checks
from perfeto.runners import run_functional, run_load
from perfeto.security import security_scan_from_results
from perfeto.utils import now_iso


def apply_sla(load: Dict[str, Any], sla: Dict[str, Any]) -> None:
    """Compare a load result with the SLA limits and store the outcome in load["sla"]."""
    p95_max, error_max = sla.get("p95_ms_max"), sla.get("error_pct_max")
    breach_p95 = p95_max is not None and load.get("p95_ms") is not None and load["p95_ms"] > p95_max
    breach_error = error_max is not None and (load.get("error_rate_pct") or 0) > error_max
    load["sla"] = {
        "p95_ms_max": p95_max,
        "error_pct_max": error_max,
        "breach_p95": breach_p95,
        "breach_error_pct": breach_error,
        "breached": breach_p95 or breach_error,
    }


def run_selected_tests(
    reqs: List[RequestDef],
    env: Dict[str, Any],
    mode: str,
    timeout_s: int,
    *,
    vus: int = 5,
    duration_s: int = 30,
    load_options: Optional[Dict[str, Any]] = None,
    sla: Optional[Dict[str, Any]] = None,
    fail_on_sla_breach: bool = False,
    advanced_security: Optional[Dict[str, Any]] = None,
    probe_writes: bool = False,
    collection_checks: Optional[List[Dict[str, Any]]] = None,
    body_chars: int = http.SAVED_BODY_CHARS_COLLECTION,
) -> Tuple[Dict[str, Any], str]:
    """
    Run every test type in `mode` (for example "api+load+security").
    Returns (payload, ui_status); the payload is a "suite" when more than one test type was selected.
    """
    selected = mode.split("+")
    advanced = {k: True for k, v in (advanced_security or {}).items() if v}
    parts: Dict[str, Dict[str, Any]] = {}

    api: Optional[Dict[str, Any]] = None
    if "api" in selected or "security" in selected:  # the security test inspects the normal responses
        api = run_functional(reqs, env, timeout_s, collection_checks=collection_checks, body_chars=body_chars)
        if "api" in selected:
            parts["api"] = api
    # Before the load test, which could get the checks rate limited.
    if "security" in selected and api is not None:
        checks = run_advanced_checks(reqs, env, api["results"], advanced, timeout_s, probe_writes) if advanced else None
        parts["security"] = security_scan_from_results(api, checks)
        parts["security"]["started_at"] = api["started_at"]  # include sending the requests
    if "load" in selected:
        parts["load"] = run_load(reqs, env, timeout_s, vus, duration_s, **(load_options or {}))
        if sla:
            apply_sla(parts["load"], sla)

    if len(selected) == 1:
        payload = parts[selected[0]]
    else:
        started_at = min(p["started_at"] for p in parts.values())
        payload = {"type": "suite", "started_at": started_at, "finished_at": now_iso(), **parts}

    sec = parts.get("security") or {}
    breached = bool(((parts.get("load") or {}).get("sla") or {}).get("breached"))
    failed_requests = any(parts[p].get("failed") for p in ("api", "load") if p in parts)
    no_answer = api is not None and bool(api["results"]) and all(r.get("status") is None for r in api["results"])
    if failed_requests or no_answer or (breached and fail_on_sla_breach):
        ui_status = "failed"
    elif sec.get("weak_or_missing") or sec.get("advanced_issues") or breached:
        ui_status = "warning"
    else:
        ui_status = "passed"
    payload["ui_status"] = ui_status

    limits: Dict[str, Any] = {}
    if sla and sla.get("p95_ms_max") is not None:
        limits["p95_ms_max"] = sla["p95_ms_max"]
    if sla and sla.get("error_pct_max") is not None:
        limits["fail_rate_pct_max"] = sla["error_pct_max"]
    payload["scores"] = compute_scores(payload, **limits)
    return payload, ui_status
