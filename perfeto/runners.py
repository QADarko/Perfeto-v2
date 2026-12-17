"""
Runners: functional and load execution; collection loading and request selection.
Supports ramp-up, error grouping, percentiles (p50/p75/p90/p95/p99), histograms,
error taxonomy, think time, weighted endpoints, and multiple executors (VUs / arrival rate).
"""
from __future__ import annotations

import base64
import concurrent.futures as futures
import os
import random
import time
from typing import Any, Dict, List, Optional, Tuple

from perfeto import assertions, http, security
from perfeto.assertions import checks_to_assertions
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
    MAX_DURATION_CAP,
    MAX_RPS_CAP,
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
    collection_checks = coll.get("checks") if isinstance(coll.get("checks"), list) else []
    return reqs, env, collection_checks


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


def percentiles_all(values: List[int]) -> Dict[str, Optional[int]]:
    """Return p50, p75, p90, p95, p99 for charting and diagnostics."""
    if not values:
        return {"p50_ms": None, "p75_ms": None, "p90_ms": None, "p95_ms": None, "p99_ms": None}
    return {
        "p50_ms": percentile(values, 0.50),
        "p75_ms": percentile(values, 0.75),
        "p90_ms": percentile(values, 0.90),
        "p95_ms": percentile(values, 0.95),
        "p99_ms": percentile(values, 0.99),
    }


# Histogram buckets (ms): 0-10, 10-50, 50-100, 100-250, 250-500, 500-1000, 1000+
HISTOGRAM_BUCKETS = [0, 10, 50, 100, 250, 500, 1000, 10**7]


def histogram_counts(values: List[int], buckets: List[int] = HISTOGRAM_BUCKETS) -> List[Dict[str, Any]]:
    """Return list of { le_ms, count } for latency distribution."""
    if not buckets or len(buckets) < 2:
        return []
    counts = [0] * (len(buckets) - 1)
    for v in values:
        if not isinstance(v, (int, float)):
            continue
        for i in range(len(buckets) - 1):
            if buckets[i] <= v < buckets[i + 1]:
                counts[i] += 1
                break
        else:
            if v >= buckets[-1]:
                counts[-1] += 1
    return [{"le_ms": buckets[i + 1], "count": counts[i]} for i in range(len(buckets) - 1)]


def error_taxonomy(samples: List[Dict[str, Any]]) -> Dict[str, int]:
    """Categorize failures: timeout, connection, status_4xx, status_5xx, assertion_failure, other."""
    out: Dict[str, int] = {
        "timeout": 0,
        "connection": 0,
        "status_4xx": 0,
        "status_5xx": 0,
        "assertion_failure": 0,
        "other": 0,
    }
    for s in samples:
        if s.get("ok"):
            continue
        err = (s.get("error") or "").lower()
        status = s.get("status") if isinstance(s.get("status"), int) else None
        if "timeout" in err or "timed out" in err or (status is None and err):
            out["timeout"] += 1
        elif "connection" in err or "refused" in err or "reset" in err or "econnrefused" in err:
            out["connection"] += 1
        elif status is not None:
            if 400 <= status < 500:
                out["status_4xx"] += 1
            elif status >= 500:
                out["status_5xx"] += 1
            else:
                out["other"] += 1
        elif s.get("assertions"):
            out["assertion_failure"] += 1
        else:
            out["other"] += 1
    return out


def run_functional(
    reqs: List[RequestDef],
    env: Dict[str, Any],
    timeout_s: int,
    collection_checks: Optional[List[Dict[str, Any]]] = None,
    body_chars: int = http.SAVED_BODY_CHARS_COLLECTION,
) -> Dict[str, Any]:
    results: List[Dict[str, Any]] = []
    started = now_iso()
    collection_checks = collection_checks or []
    for r in reqs:
        pr = prepare_request(r, env)
        assert_header = next((v for k, v in pr.headers.items() if k.lower() == "x-perfeto-assert"), None)
        assertion_list = list(assertions.parse_assertions(assert_header))
        request_checks = getattr(r, "checks", None) or []
        assertion_list.extend(checks_to_assertions(request_checks))
        assertion_list.extend(checks_to_assertions(collection_checks))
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
            "body_preview": (res.body_text or "")[:body_chars] if res.body_text else None,
        })
    finished = now_iso()
    latencies = [x["elapsed_ms"] for x in results if isinstance(x.get("elapsed_ms"), (int, float))]
    by_type: Dict[str, Dict[str, int]] = {}
    total_checks_passed = 0
    total_checks_failed = 0
    for res in results:
        for d in res.get("assertions") or []:
            t = d.get("type") or "unknown"
            by_type.setdefault(t, {"passed": 0, "failed": 0})
            if d.get("ok"):
                by_type[t]["passed"] += 1
                total_checks_passed += 1
            else:
                by_type[t]["failed"] += 1
                total_checks_failed += 1
    checks_summary = {
        "total": total_checks_passed + total_checks_failed,
        "passed": total_checks_passed,
        "failed": total_checks_failed,
        "by_type": by_type,
    }
    return {
        "type": "functional",
        "started_at": started,
        "finished_at": finished,
        "count": len(results),
        "passed": sum(1 for x in results if x["ok"]),
        "failed": sum(1 for x in results if not x["ok"]),
        "results": results,
        "avg_ms": int(sum(latencies) / len(latencies)) if latencies else None,
        "p90_ms": percentile([int(x) for x in latencies], 0.90) if latencies else None,
        "p95_ms": percentile([int(x) for x in latencies], 0.95) if latencies else None,
        "p99_ms": percentile([int(x) for x in latencies], 0.99) if latencies else None,
        "checks_summary": checks_summary,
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
    reqs: List[RequestDef],
    env: Dict[str, Any],
    timeout_s: int,
    vus: int,
    duration_s: int,
    ramp_up_s: int = 0,
    *,
    stages: Optional[List[Dict[str, Any]]] = None,
    stress: Optional[Dict[str, Any]] = None,
    think_time_min_ms: Optional[int] = None,
    think_time_max_ms: Optional[int] = None,
    think_time_ms: Optional[int] = None,
    weights: Optional[List[int]] = None,
) -> Dict[str, Any]:
    if vus > MAX_VUS_CAP:
        die(f"Refusing to run: vus={vus} exceeds MAX_VUS_CAP={MAX_VUS_CAP} (safety).")
    started_at = now_iso()
    req_list = list(reqs)
    if not req_list:
        die("No requests to load test.")
    # Think time: fixed or min/max range (ms -> seconds for sleep)
    think_min_s: float = 0.0
    think_max_s: float = 0.0
    if think_time_ms is not None and think_time_ms > 0:
        think_min_s = think_max_s = think_time_ms / 1000.0
    elif think_time_min_ms is not None or think_time_max_ms is not None:
        think_min_s = (think_time_min_ms or 0) / 1000.0
        think_max_s = (think_time_max_ms or 0) / 1000.0
        if think_max_s < think_min_s:
            think_max_s = think_min_s
    # Weights: same length as req_list; None or all zero -> equal weight
    use_weights: Optional[List[int]] = None
    if weights is not None and len(weights) == len(req_list) and sum(weights) > 0:
        use_weights = [max(0, w) for w in weights]

    all_samples: List[Dict[str, Any]] = []
    stage_summaries: List[Dict[str, Any]] = []

    def pick_request(round_robin_index: int) -> RequestDef:
        if use_weights:
            return random.choices(req_list, weights=use_weights, k=1)[0]
        return req_list[round_robin_index % len(req_list)]

    def apply_think_time() -> None:
        if think_max_s <= 0:
            return
        delay = think_min_s if think_min_s >= think_max_s else random.uniform(think_min_s, think_max_s)
        if delay > 0:
            time.sleep(delay)

    def run_stage(
        stage_vus: int,
        stage_duration_s: int,
        stage_ramp: int = 0,
        warmup_s: int = 0,
        graceful_stop_s: int = 0,
    ) -> List[Dict[str, Any]]:
        t_start = time.time()
        t_warmup_end = t_start + warmup_s
        t_issue_end = t_start + warmup_s + stage_duration_s
        stage_ramp = min(max(0, stage_ramp), stage_duration_s)
        samples: List[Dict[str, Any]] = []

        def vu_loop(vu_id: int) -> List[Dict[str, Any]]:
            local: List[Dict[str, Any]] = []
            if warmup_s > 0 and time.time() < t_warmup_end:
                time.sleep(min(warmup_s, t_warmup_end - time.time()))
            if stage_ramp > 0 and stage_vus > 1:
                delay = (vu_id - 1) / stage_vus * stage_ramp
                if delay > 0:
                    time.sleep(delay)
            i = 0
            while time.time() < t_issue_end:
                req = pick_request(i)
                s = load_worker(req, env, timeout_s)
                s["vu"] = vu_id
                if time.time() >= t_warmup_end:
                    local.append(s)
                apply_think_time()
                i += 1
            if graceful_stop_s > 0:
                time.sleep(graceful_stop_s)
            return local

        with futures.ThreadPoolExecutor(max_workers=stage_vus) as ex:
            for f in futures.as_completed([ex.submit(vu_loop, i + 1) for i in range(stage_vus)]):
                samples.extend(f.result())
        return samples

    def _run_stage_arrival_rate(
        stage: Dict[str, Any],
        req_list_inner: List[RequestDef],
        env_inner: Dict[str, Any],
        timeout_inner: int,
    ) -> List[Dict[str, Any]]:
        target_rps = stage["target_rps"]
        sd = stage["duration_s"]
        warmup_s = stage["warmup_s"]
        graceful_stop_s = stage["graceful_stop_s"]
        t_start = time.time()
        t_warmup_end = t_start + warmup_s
        t_issue_end = t_start + warmup_s + sd
        interval = 1.0 / target_rps if target_rps > 0 else 1.0
        samples: List[Dict[str, Any]] = []
        next_ts = time.time()
        i = 0
        while time.time() < t_issue_end:
            now = time.time()
            if now < next_ts:
                time.sleep(min(next_ts - now, 0.1))
                continue
            req = pick_request(i)
            s = load_worker(req, env_inner, timeout_inner)
            s["vu"] = 1
            if now >= t_warmup_end:
                samples.append(s)
            apply_think_time()
            next_ts = next_ts + interval
            if next_ts < now:
                next_ts = now + interval
            i += 1
        if graceful_stop_s > 0:
            time.sleep(graceful_stop_s)
        return samples

    def _run_stage_ramping_arrival_rate(
        stage: Dict[str, Any],
        req_list_inner: List[RequestDef],
        env_inner: Dict[str, Any],
        timeout_inner: int,
    ) -> List[Dict[str, Any]]:
        start_rps = stage["start_rps"]
        end_rps = stage["end_rps"]
        sd = stage["duration_s"]
        warmup_s = stage["warmup_s"]
        graceful_stop_s = stage["graceful_stop_s"]
        t_start = time.time()
        t_warmup_end = t_start + warmup_s
        t_issue_end = t_start + warmup_s + sd
        samples: List[Dict[str, Any]] = []
        i = 0
        while time.time() < t_issue_end:
            now = time.time()
            elapsed = now - t_start - warmup_s
            if elapsed < 0:
                time.sleep(min(0.1, t_warmup_end - now))
                continue
            progress = min(1.0, elapsed / sd) if sd > 0 else 1.0
            current_rps = start_rps + (end_rps - start_rps) * progress
            current_rps = max(0.1, current_rps)
            interval = 1.0 / current_rps
            req = pick_request(i)
            s = load_worker(req, env_inner, timeout_inner)
            s["vu"] = 1
            if now >= t_warmup_end:
                samples.append(s)
            apply_think_time()
            time.sleep(max(0, interval - (time.time() - now)))
            i += 1
        if graceful_stop_s > 0:
            time.sleep(graceful_stop_s)
        return samples

    def _run_stage_ramping_vus(
        stage: Dict[str, Any],
        req_list_inner: List[RequestDef],
        env_inner: Dict[str, Any],
        timeout_inner: int,
    ) -> List[Dict[str, Any]]:
        start_vus = stage["start_vus"]
        end_vus = stage["end_vus"]
        sd = stage["duration_s"]
        warmup_s = stage["warmup_s"]
        graceful_stop_s = stage["graceful_stop_s"]
        t_start = time.time()
        t_warmup_end = t_start + warmup_s
        t_issue_end = t_start + warmup_s + sd
        num_vus = max(start_vus, end_vus)
        ramp_duration = sd * (1.0 - min(start_vus, end_vus) / num_vus) if num_vus > 0 else 0
        samples: List[Dict[str, Any]] = []

        def ramping_vu_loop(vu_id: int) -> List[Dict[str, Any]]:
            local: List[Dict[str, Any]] = []
            if warmup_s > 0:
                time.sleep(min(warmup_s, t_warmup_end - time.time()))
            start_delay = (vu_id - 1) * ramp_duration / num_vus if num_vus > 1 else 0
            if start_delay > 0:
                time.sleep(start_delay)
            i = 0
            while time.time() < t_issue_end:
                req = pick_request(i)
                s = load_worker(req, env_inner, timeout_inner)
                s["vu"] = vu_id
                if time.time() >= t_warmup_end:
                    local.append(s)
                apply_think_time()
                i += 1
            if graceful_stop_s > 0:
                time.sleep(graceful_stop_s)
            return local

        with futures.ThreadPoolExecutor(max_workers=num_vus) as ex:
            for f in futures.as_completed([ex.submit(ramping_vu_loop, j + 1) for j in range(num_vus)]):
                samples.extend(f.result())
        return samples

    def _normalize_stage(s: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        try:
            executor = (s.get("executor") or "constant-vus")
            if executor not in ("constant-vus", "ramping-vus", "constant-arrival-rate", "ramping-arrival-rate"):
                executor = "constant-vus"
            warmup_s = max(0, int(s.get("warmup_s") or 0))
            graceful_stop_s = max(0, int(s.get("graceful_stop_s") or 0))
            sd = int(s.get("duration_s") or duration_s)
            if sd < 1:
                return None
            stage_out: Dict[str, Any] = {
                "executor": executor,
                "warmup_s": warmup_s,
                "duration_s": sd,
                "graceful_stop_s": graceful_stop_s,
            }
            if executor == "constant-vus":
                sv = min(int(s.get("vus") or vus), MAX_VUS_CAP)
                if sv < 1:
                    return None
                stage_out["vus"] = sv
                stage_out["ramp_up_s"] = min(max(0, int(s.get("ramp_up_s") or 0)), sd)
            elif executor == "ramping-vus":
                start_vus = min(max(1, int(s.get("start_vus") or s.get("vus") or vus)), MAX_VUS_CAP)
                end_vus = min(max(1, int(s.get("end_vus") or s.get("vus") or vus)), MAX_VUS_CAP)
                if start_vus < 1 or end_vus < 1:
                    return None
                stage_out["start_vus"] = start_vus
                stage_out["end_vus"] = end_vus
                stage_out["vus"] = max(start_vus, end_vus)
            elif executor == "constant-arrival-rate":
                target_rps = min(max(0.1, float(s.get("target_rps") or 10)), MAX_RPS_CAP)
                stage_out["target_rps"] = target_rps
            elif executor == "ramping-arrival-rate":
                start_rps = min(max(0.1, float(s.get("start_rps") or 1)), MAX_RPS_CAP)
                end_rps = min(max(0.1, float(s.get("end_rps") or 10)), MAX_RPS_CAP)
                stage_out["start_rps"] = start_rps
                stage_out["end_rps"] = end_rps
            return stage_out
        except (TypeError, ValueError):
            return None

    stages_to_run: List[Dict[str, Any]] = []
    if stages:
        total_planned = 0
        for s in stages:
            st = _normalize_stage(s)
            if st is None:
                continue
            stage_total = st["warmup_s"] + st["duration_s"] + st["graceful_stop_s"]
            if total_planned + stage_total > MAX_DURATION_CAP:
                break
            total_planned += stage_total
            stages_to_run.append(st)
    elif stress and stress.get("enabled"):
        max_vus = min(int(stress.get("max_vus") or MAX_VUS_CAP), MAX_VUS_CAP)
        step_vus = int(stress.get("step_vus") or max(1, vus))
        step_dur = int(stress.get("step_duration_s") or max(10, duration_s))
        max_dur = min(int(stress.get("max_duration_s") or max(60, duration_s)), MAX_DURATION_CAP)
        current_vus = min(max(1, vus), max_vus)
        elapsed = 0
        while elapsed < max_dur:
            stages_to_run.append({
                "executor": "constant-vus",
                "vus": current_vus,
                "duration_s": min(step_dur, max_dur - elapsed),
                "ramp_up_s": 0,
                "warmup_s": 0,
                "graceful_stop_s": 0,
            })
            current_vus = min(current_vus + max(1, step_vus), max_vus)
            elapsed += step_dur
    else:
        stages_to_run = [{
            "executor": "constant-vus",
            "vus": vus,
            "duration_s": duration_s,
            "ramp_up_s": ramp_up_s,
            "warmup_s": 0,
            "graceful_stop_s": 0,
        }]

    stopped_early = False
    for idx, stage in enumerate(stages_to_run, start=1):
        executor = stage.get("executor") or "constant-vus"
        if executor == "constant-arrival-rate":
            stage_samples = _run_stage_arrival_rate(stage, req_list, env, timeout_s)
        elif executor == "ramping-arrival-rate":
            stage_samples = _run_stage_ramping_arrival_rate(stage, req_list, env, timeout_s)
        elif executor == "ramping-vus":
            stage_samples = _run_stage_ramping_vus(stage, req_list, env, timeout_s)
        else:
            sv = int(stage.get("vus") or vus)
            sd = int(stage.get("duration_s") or duration_s)
            sr = int(stage.get("ramp_up_s") or 0)
            warmup_s = int(stage.get("warmup_s") or 0)
            graceful_stop_s = int(stage.get("graceful_stop_s") or 0)
            stage_samples = run_stage(sv, sd, sr, warmup_s, graceful_stop_s)
        all_samples.extend(stage_samples)
        stage_failed = sum(1 for s in stage_samples if not s.get("ok"))
        stage_error_pct = round(100.0 * stage_failed / len(stage_samples), 2) if stage_samples else 0.0
        sd = int(stage.get("duration_s") or duration_s)
        stage_summaries.append({
            "index": idx,
            "executor": executor,
            "vus": stage.get("vus") if executor in ("constant-vus", "ramping-vus") else None,
            "duration_s": sd,
            "samples": len(stage_samples),
            "failed": stage_failed,
            "error_rate_pct": stage_error_pct,
        })
        if stress and stress.get("enabled") and stress.get("error_rate_pct") is not None:
            if stage_error_pct > float(stress.get("error_rate_pct")):
                stopped_early = True
                break

    latencies = [s["elapsed_ms"] for s in all_samples if isinstance(s.get("elapsed_ms"), int)]
    ok_count = sum(1 for s in all_samples if s.get("ok"))
    fail_count = len(all_samples) - ok_count
    rate_limit_count = sum(1 for s in all_samples if _rate_limit_detected(s))
    n_samples = len(all_samples)
    total_duration = sum(s["duration_s"] for s in stage_summaries) or duration_s  # only stages that really ran
    p_all = percentiles_all(latencies) if latencies else {}
    summary = {
        "type": "load",
        "started_at": started_at,
        "finished_at": now_iso(),
        "vus": vus,
        "duration_s": total_duration,
        "ramp_up_s": ramp_up_s,
        "samples": n_samples,
        "ok": ok_count,
        "failed": fail_count,
        "rate_limit_429_or_headers": rate_limit_count,
        "avg_ms": int(sum(latencies) / len(latencies)) if latencies else None,
        "p50_ms": p_all.get("p50_ms"),
        "p75_ms": p_all.get("p75_ms"),
        "p90_ms": p_all.get("p90_ms"),
        "p95_ms": p_all.get("p95_ms"),
        "p99_ms": p_all.get("p99_ms"),
        "histogram": histogram_counts(latencies) if latencies else [],
        "error_taxonomy": error_taxonomy(all_samples),
        "rps": round(n_samples / total_duration, 2) if total_duration else None,
        "achieved_rps": round(n_samples / total_duration, 2) if total_duration else None,
        "pacing": {
            "think_time_min_ms": think_time_min_ms if think_time_min_ms is not None else (think_time_ms if think_time_ms else None),
            "think_time_max_ms": think_time_max_ms if think_time_max_ms is not None else (think_time_ms if think_time_ms else None),
            "weighted_endpoints": use_weights is not None,
        },
        "error_rate_pct": round(100.0 * fail_count / n_samples, 2) if n_samples else None,
        "by_request": {},
        "results": all_samples[:2000],
        "truncated": len(all_samples) > 2000,
        "stages": stage_summaries if len(stages_to_run) > 1 or stages else [],
        "stress": {
            "enabled": bool(stress and stress.get("enabled")),
            "error_rate_pct": stress.get("error_rate_pct") if stress else None,
            "stopped_early": stopped_early,
        },
    }
    per: Dict[str, List[int]] = {}
    per_fail: Dict[str, int] = {}
    error_groups: Dict[tuple, int] = {}
    for s in all_samples:
        key = s["name_path"]
        per.setdefault(key, []).append(s.get("elapsed_ms", 0))
        if not s.get("ok"):
            per_fail[key] = per_fail.get(key, 0) + 1
            status = s.get("status") if isinstance(s.get("status"), int) else None
            err = (s.get("error") or "")[:200].strip() or "(no message)"
            group_key = (status, err)
            error_groups[group_key] = error_groups.get(group_key, 0) + 1
    for k, vals in per.items():
        vals2 = [v for v in vals if isinstance(v, int)]
        p_req = percentiles_all(vals2) if vals2 else {}
        n_req = len(vals2)
        summary["by_request"][k] = {
            "samples": n_req,
            "rps": round(n_req / total_duration, 2) if total_duration and n_req else None,
            "avg_ms": int(sum(vals2) / len(vals2)) if vals2 else None,
            "p50_ms": p_req.get("p50_ms"),
            "p75_ms": p_req.get("p75_ms"),
            "p90_ms": p_req.get("p90_ms"),
            "p95_ms": p_req.get("p95_ms"),
            "p99_ms": p_req.get("p99_ms"),
            "histogram": histogram_counts(vals2) if vals2 else [],
            "failed": per_fail.get(k, 0),
        }
    summary["error_groups"] = [
        {"status": status, "error": err, "count": count}
        for (status, err), count in sorted(error_groups.items(), key=lambda x: -x[1])[:20]
    ]
    return summary
