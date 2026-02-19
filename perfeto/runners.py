# Runners: functional, load; collection loading and request selection.
from __future__ import annotations

import base64
import concurrent.futures as futures
import os
import time
from typing import Any, Dict, List, Optional

from perfeto import assertions, http, security
from perfeto.postman import RequestDef, to_request_defs
from perfeto.utils import (
    DEFAULT_TIMEOUT_S,
    ensure_project,
    flatten_env,
    get_workspace_paths,
    read_json,
    resolve_vars,
    now_iso,
    die,
    MAX_VUS_CAP,
)


def load_project_collection_env(
    workspace_id: Optional[str] = None,
    environment: Optional[str] = None,
    collection_file: Optional[str] = None,
    env_file: Optional[str] = None,
) -> tuple[List[RequestDef], Dict[str, Any]]:
    if collection_file is not None and env_file is not None:
        coll_file, env_file_to_use = collection_file, env_file
    else:
        ensure_project()
        coll_file, env_file_to_use, _ = get_workspace_paths(workspace_id, environment)
    if not os.path.isfile(coll_file):
        die("No collection imported. Run: python perfeto.py import-postman <collection.json> --env <env.json>")
    coll = read_json(coll_file)
    if not os.path.isfile(env_file_to_use) and environment and collection_file is None:
        _, env_file_to_use, _ = get_workspace_paths(workspace_id, None)
    env = flatten_env(read_json(env_file_to_use)) if os.path.isfile(env_file_to_use) else {}
    reqs = to_request_defs(coll)
    return reqs, env


def prepare_request(req: RequestDef, env: Dict[str, Any]) -> RequestDef:
    url = resolve_vars(req.url, env)
    headers = {k: resolve_vars(v, env) for k, v in req.headers.items()}
    body = resolve_vars(req.body, env) if req.body is not None else None
    if "authorization" not in {k.lower() for k in headers.keys()}:
        u, p = env.get("basic_user"), env.get("basic_pass")
        if u is not None and p is not None:
            token = base64.b64encode(f"{u}:{p}".encode("utf-8")).decode("ascii")
            headers["Authorization"] = f"Basic {token}"
    return RequestDef(name_path=req.name_path, method=req.method, url=url, headers=headers, body=body)


def select_requests(
    all_reqs: List[RequestDef],
    name_path: Optional[str],
    is_collection: bool,
    index: Optional[int] = None,
) -> List[RequestDef]:
    if index is not None:
        if index < 0 or index >= len(all_reqs):
            die(f"Index out of range. Valid range: 0–{len(all_reqs)-1}")
        return [all_reqs[index]]
    if is_collection:
        return all_reqs
    if not name_path:
        die("Provide either --collection or --request <name_path>")
    for r in all_reqs:
        if r.name_path == name_path:
            return [r]
    matches = [r for r in all_reqs if name_path.lower() in r.name_path.lower()]
    if len(matches) == 1:
        return matches
    if not matches:
        die(f"Request not found: {name_path}")
    die(f"Multiple requests match '{name_path}'. Use the full name_path. Matches:\n  - " + "\n  - ".join(m.name_path for m in matches))


def percentile(values: List[int], p: float) -> Optional[int]:
    if not values:
        return None
    vals = sorted(values)
    k = int(round((len(vals) - 1) * p))
    return vals[min(max(k, 0), len(vals) - 1)]


def run_functional(reqs: List[RequestDef], env: Dict[str, Any], timeout_s: int) -> Dict[str, Any]:
    results: List[Dict[str, Any]] = []
    started = now_iso()
    for r in reqs:
        pr = prepare_request(r, env)
        assert_header = next((v for k, v in pr.headers.items() if k.lower() == "x-perfeto-assert"), None)
        assertion_list = assertions.parse_assertions(assert_header)
        res = http.http_request(pr.method, pr.url, pr.headers, pr.body, timeout_s)
        passed, assert_details = assertions.run_assertions(res, assertion_list)
        results.append({
            "name_path": pr.name_path,
            "method": pr.method,
            "url": pr.url,
            "elapsed_ms": res.elapsed_ms,
            "status": res.status,
            "ok": bool(res.ok and passed),
            "error": res.error,
            "assertions": assert_details,
            "response_headers": res.headers,
            "body_preview": (res.body_text or "")[:2000] if res.body_text else None,
        })
    finished = now_iso()
    latencies = [r["elapsed_ms"] for r in results if isinstance(r.get("elapsed_ms"), (int, float))]
    return {
        "type": "functional",
        "started_at": started,
        "finished_at": finished,
        "count": len(results),
        "passed": sum(1 for x in results if x["ok"]),
        "failed": sum(1 for x in results if not x["ok"]),
        "results": results,
        "avg_ms": int(sum(latencies) / len(latencies)) if latencies else None,
        "p95_ms": percentile([int(x) for x in latencies], 0.95) if latencies else None,
        "p99_ms": percentile([int(x) for x in latencies], 0.99) if latencies else None,
    }


def load_worker(req: RequestDef, env: Dict[str, Any], timeout_s: int) -> Dict[str, Any]:
    pr = prepare_request(req, env)
    res = http.http_request(pr.method, pr.url, pr.headers, pr.body, timeout_s)
    return {
        "name_path": pr.name_path,
        "elapsed_ms": res.elapsed_ms,
        "status": res.status,
        "ok": bool(res.ok),
        "error": res.error,
        "ts": time.time(),
        "response_headers": res.headers,
    }


def _rate_limit_detected(sample: Dict[str, Any]) -> bool:
    if sample.get("status") == 429:
        return True
    headers = sample.get("response_headers") or {}
    if any(k.startswith("x-ratelimit") or k.lower() == "retry-after" for k in headers):
        if sample.get("status") and 400 <= sample["status"] < 500:
            return True
    return False


def run_load(
    reqs: List[RequestDef], env: Dict[str, Any], timeout_s: int, vus: int, duration_s: int
) -> Dict[str, Any]:
    if vus > MAX_VUS_CAP:
        die(f"Refusing to run: vus={vus} exceeds MAX_VUS_CAP={MAX_VUS_CAP} (safety).")
    started_at = now_iso()
    t_end = time.time() + duration_s
    req_list = list(reqs)
    if not req_list:
        die("No requests to load test.")
    all_samples: List[Dict[str, Any]] = []

    def vu_loop(vu_id: int) -> List[Dict[str, Any]]:
        samples: List[Dict[str, Any]] = []
        i = 0
        while time.time() < t_end:
            req = req_list[i % len(req_list)]
            s = load_worker(req, env, timeout_s)
            s["vu"] = vu_id
            samples.append(s)
            i += 1
        return samples

    with futures.ThreadPoolExecutor(max_workers=vus) as ex:
        for f in futures.as_completed([ex.submit(vu_loop, i + 1) for i in range(vus)]):
            all_samples.extend(f.result())

    latencies = [s["elapsed_ms"] for s in all_samples if isinstance(s.get("elapsed_ms"), int)]
    ok_count = sum(1 for s in all_samples if s.get("ok"))
    fail_count = len(all_samples) - ok_count
    rate_limit_count = sum(1 for s in all_samples if _rate_limit_detected(s))
    n_samples = len(all_samples)
    summary = {
        "type": "load",
        "started_at": started_at,
        "finished_at": now_iso(),
        "vus": vus,
        "duration_s": duration_s,
        "samples": n_samples,
        "ok": ok_count,
        "failed": fail_count,
        "rate_limit_429_or_headers": rate_limit_count,
        "avg_ms": int(sum(latencies) / len(latencies)) if latencies else None,
        "p50_ms": percentile(latencies, 0.50),
        "p95_ms": percentile(latencies, 0.95),
        "p99_ms": percentile(latencies, 0.99),
        "rps": round(n_samples / duration_s, 2) if duration_s else None,
        "error_rate_pct": round(100.0 * fail_count / n_samples, 2) if n_samples else None,
        "by_request": {},
        "results": all_samples[:2000],
        "truncated": len(all_samples) > 2000,
    }
    per: Dict[str, List[int]] = {}
    per_fail: Dict[str, int] = {}
    for s in all_samples:
        key = s["name_path"]
        per.setdefault(key, []).append(s.get("elapsed_ms", 0))
        if not s.get("ok"):
            per_fail[key] = per_fail.get(key, 0) + 1
    for k, vals in per.items():
        vals2 = [v for v in vals if isinstance(v, int)]
        summary["by_request"][k] = {
            "samples": len(vals2),
            "avg_ms": int(sum(vals2) / len(vals2)) if vals2 else None,
            "p50_ms": percentile(vals2, 0.50),
            "p95_ms": percentile(vals2, 0.95),
            "failed": per_fail.get(k, 0),
        }
    return summary
