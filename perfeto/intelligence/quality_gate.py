# Quality gate: configurable thresholds and explicit failure reasons.
from __future__ import annotations

from typing import Any, Dict, List, TypedDict


class QualityGateResult(TypedDict):
    passed: bool
    reasons: List[str]


def evaluate_quality_gate(
    payload: Dict[str, Any],
    *,
    p95_ms_max: int = 2000,
    fail_rate_pct_max: float = 5.0,
    security_score_min: int = 60,
) -> QualityGateResult:
    """Evaluate run against thresholds. Returns passed and list of failure reasons."""
    reasons = get_failure_reasons(
        payload,
        p95_ms_max=p95_ms_max,
        fail_rate_pct_max=fail_rate_pct_max,
        security_score_min=security_score_min,
    )
    return {"passed": len(reasons) == 0, "reasons": reasons}


def get_failure_reasons(
    payload: Dict[str, Any],
    *,
    p95_ms_max: int = 2000,
    fail_rate_pct_max: float = 5.0,
    security_score_min: int = 60,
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

    elif run_type == "load":
        failed = int(payload.get("failed") or 0)
        samples = int(payload.get("samples") or 0)
        error_rate = float(payload.get("error_rate_pct") or 0)
        p95 = payload.get("p95_ms")
        if failed > 0 and samples > 0:
            reasons.append(f"Failure rate exceeded: {failed} failed out of {samples} samples.")
        if error_rate > fail_rate_pct_max:
            reasons.append(
                f"Error rate {error_rate}% exceeds maximum allowed ({fail_rate_pct_max}%)."
            )
        if p95 is not None and int(p95) > p95_ms_max:
            reasons.append(f"P95 latency {p95} ms exceeds maximum allowed ({p95_ms_max} ms).")

    elif run_type == "security":
        count = int(payload.get("count") or 0)
        https_ok = int(payload.get("https_ok") or 0)
        weak = int(payload.get("weak_or_missing") or 0)
        base = (100.0 * https_ok / count) if count else 0
        penalty = min(40, weak * 10)
        score = max(0, base - penalty)
        if score < security_score_min:
            reasons.append(
                f"Security score {int(score)} is below minimum required ({security_score_min})."
            )
        if weak > 0:
            reasons.append(f"{weak} endpoint(s) with weak or missing security headers.")

    elif run_type == "suite":
        api = payload.get("api") or {}
        load = payload.get("load") or {}
        sec = payload.get("security") or {}
        opts = {"p95_ms_max": p95_ms_max, "fail_rate_pct_max": fail_rate_pct_max, "security_score_min": security_score_min}
        if get_failure_reasons(api, **opts):
            reasons.append("API (functional) run did not pass quality gate.")
        if get_failure_reasons(load, **opts):
            reasons.append("Load run did not pass quality gate.")
        if get_failure_reasons(sec, security_score_min=security_score_min):
            reasons.append("Security run did not pass quality gate.")

    return reasons
