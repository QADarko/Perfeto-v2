# Quality gate: configurable thresholds and explicit failure reasons.
from __future__ import annotations

from typing import Any, Dict, List, Optional, TypedDict


class QualityGateResult(TypedDict):
    passed: bool
    reasons: List[str]


def evaluate_quality_gate(
    payload: Dict[str, Any],
    *,
    p95_ms_max: Optional[int] = 2000,
    p99_ms_max: Optional[int] = None,
    avg_ms_max: Optional[int] = None,
    fail_rate_pct_max: float = 5.0,
    rps_min: Optional[float] = None,
    security_score_min: int = 60,
    per_endpoint: Optional[List[Dict[str, Any]]] = None,
) -> QualityGateResult:
    """Evaluate run against thresholds. Returns passed and list of failure reasons."""
    reasons = get_failure_reasons(
        payload,
        p95_ms_max=p95_ms_max,
        p99_ms_max=p99_ms_max,
        avg_ms_max=avg_ms_max,
        fail_rate_pct_max=fail_rate_pct_max,
        rps_min=rps_min,
        security_score_min=security_score_min,
        per_endpoint=per_endpoint,
    )
    return {"passed": len(reasons) == 0, "reasons": reasons}


def compute_security_score(payload: Dict[str, Any]) -> float:
    """
    Compute security score in range [0, 100] from HTTPS compliance and header hygiene.
    Uses findings when available; falls back to weak/count ratio.
    """
    count = int(payload.get("count") or 0)
    https_ok_raw = int(payload.get("https_ok") or 0)
    weak_raw = int(payload.get("weak_or_missing") or 0)
    if count <= 0:
        return 0.0

    https_ok = max(0, min(https_ok_raw, count))
    weak = max(0, min(weak_raw, count))
    https_ratio = https_ok / count

    findings = payload.get("findings") or []
    if isinstance(findings, list) and findings:
        total_missing = 0
        for f in findings:
            if isinstance(f, dict):
                total_missing += len(f.get("missing_headers") or [])
        # Current security scan checks 6 canonical security headers.
        max_missing = max(1, len(findings) * 6)
        header_ratio = max(0.0, min(1.0, 1.0 - (float(total_missing) / float(max_missing))))
    else:
        header_ratio = max(0.0, min(1.0, 1.0 - (float(weak) / float(count))))

    score = 100.0 * (0.6 * https_ratio + 0.4 * header_ratio)
    score -= min(20.0, (float(weak) / float(count)) * 20.0)
    return max(0.0, min(100.0, score))


def get_failure_reasons(
    payload: Dict[str, Any],
    *,
    p95_ms_max: Optional[int] = 2000,
    p99_ms_max: Optional[int] = None,
    avg_ms_max: Optional[int] = None,
    fail_rate_pct_max: float = 5.0,
    rps_min: Optional[float] = None,
    security_score_min: int = 60,
    per_endpoint: Optional[List[Dict[str, Any]]] = None,
) -> List[str]:
    """
    Evaluate payload against thresholds. Returns list of human-readable failure reasons.
    Empty list means the run would pass the quality gate.
    """
    reasons: List[str] = []
    run_type = payload.get("type") or ""

    if run_type == "functional":
        failed = int(payload.get("failed") or 0)
        total = int(payload.get("count") or 0)
        if failed > 0:
            pct = round(100.0 * failed / total, 1) if total else 100
            reasons.append(f"Failure rate exceeded: {failed} failed ({pct}% of {total} requests).")
        if avg_ms_max is not None:
            avg = payload.get("avg_ms")
            if avg is not None and int(avg) > avg_ms_max:
                reasons.append(f"Avg latency {avg} ms exceeds maximum allowed ({avg_ms_max} ms).")
        if p95_ms_max is not None:
            p95 = payload.get("p95_ms")
            if p95 is not None and int(p95) > p95_ms_max:
                reasons.append(f"P95 latency {p95} ms exceeds maximum allowed ({p95_ms_max} ms).")
        if p99_ms_max is not None:
            p99 = payload.get("p99_ms")
            if p99 is not None and int(p99) > p99_ms_max:
                reasons.append(f"P99 latency {p99} ms exceeds maximum allowed ({p99_ms_max} ms).")

    elif run_type == "load":
        failed = int(payload.get("failed") or 0)
        samples = int(payload.get("samples") or 0)
        error_rate = float(payload.get("error_rate_pct") or 0)
        p95 = payload.get("p95_ms")
        p99 = payload.get("p99_ms")
        avg = payload.get("avg_ms")
        rps = payload.get("rps")
        if failed > 0 and samples > 0:
            reasons.append(f"Failure rate exceeded: {failed} failed out of {samples} samples.")
        if error_rate > fail_rate_pct_max:
            reasons.append(
                f"Error rate {error_rate}% exceeds maximum allowed ({fail_rate_pct_max}%)."
            )
        if p95_ms_max is not None and p95 is not None and int(p95) > p95_ms_max:
            reasons.append(f"P95 latency {p95} ms exceeds maximum allowed ({p95_ms_max} ms).")
        if p99_ms_max is not None and p99 is not None and int(p99) > p99_ms_max:
            reasons.append(f"P99 latency {p99} ms exceeds maximum allowed ({p99_ms_max} ms).")
        if avg_ms_max is not None and avg is not None and int(avg) > avg_ms_max:
            reasons.append(f"Avg latency {avg} ms exceeds maximum allowed ({avg_ms_max} ms).")
        if rps_min is not None and rps is not None and float(rps) < rps_min:
            reasons.append(f"Throughput {rps} rps is below minimum required ({rps_min} rps).")
        by_request = payload.get("by_request") or {}
        if per_endpoint:
            for ep in per_endpoint:
                name_path = ep.get("name_path") or ep.get("endpoint")
                if not name_path or name_path not in by_request:
                    continue
                br = by_request[name_path]
                ep_p95_max = ep.get("p95_ms_max")
                ep_p99_max = ep.get("p99_ms_max")
                ep_avg_max = ep.get("avg_ms_max")
                ep_err_max = ep.get("error_rate_pct_max")
                if ep_p95_max is not None:
                    v = br.get("p95_ms")
                    if v is not None and int(v) > int(ep_p95_max):
                        reasons.append(f"Endpoint {name_path}: P95 {v} ms > {ep_p95_max} ms.")
                if ep_p99_max is not None:
                    v = br.get("p99_ms")
                    if v is not None and int(v) > int(ep_p99_max):
                        reasons.append(f"Endpoint {name_path}: P99 {v} ms > {ep_p99_max} ms.")
                if ep_avg_max is not None:
                    v = br.get("avg_ms")
                    if v is not None and int(v) > int(ep_avg_max):
                        reasons.append(f"Endpoint {name_path}: avg {v} ms > {ep_avg_max} ms.")
                if ep_err_max is not None and samples > 0:
                    failed_ep = int(br.get("failed") or 0)
                    samples_ep = int(br.get("samples") or br.get("count") or 0)
                    if samples_ep > 0 and (100.0 * failed_ep / samples_ep) > float(ep_err_max):
                        reasons.append(f"Endpoint {name_path}: error rate exceeds {ep_err_max}%.")

    elif run_type == "security":
        weak = int(payload.get("weak_or_missing") or 0)
        score = compute_security_score(payload)
        if score < security_score_min:
            reasons.append(
                f"Security score {int(score)} is below minimum required ({security_score_min})."
            )
        if weak > 0:
            reasons.append(f"{weak} endpoint(s) with weak or missing security headers.")
        advanced = int(payload.get("advanced_issues") or 0)
        if advanced > 0:
            reasons.append(f"{advanced} issue(s) found by the advanced security checks.")

    elif run_type == "suite":
        api = payload.get("api") or {}
        load = payload.get("load") or {}
        sec = payload.get("security") or {}
        opts = {
            "p95_ms_max": p95_ms_max,
            "p99_ms_max": p99_ms_max,
            "avg_ms_max": avg_ms_max,
            "fail_rate_pct_max": fail_rate_pct_max,
            "rps_min": rps_min,
            "security_score_min": security_score_min,
            "per_endpoint": per_endpoint,
        }
        for r in get_failure_reasons(api, **opts):
            reasons.append(f"[API] {r}")
        for r in get_failure_reasons(load, **opts):
            reasons.append(f"[Load] {r}")
        for r in get_failure_reasons(sec, security_score_min=security_score_min):
            reasons.append(f"[Security] {r}")

    return reasons
