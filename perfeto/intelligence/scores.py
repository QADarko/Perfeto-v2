# Formalized scoring: Security (0-100, grade A-F), Stability (0-10), Quality Gate, degradation, failure reasons.
from __future__ import annotations

from typing import Any, Dict, List

from perfeto.intelligence.quality_gate import get_failure_reasons
from perfeto.intelligence.insights import generate_insights

DEFAULT_P95_MS_MAX = 2000
DEFAULT_FAIL_RATE_PCT_MAX = 5.0
DEFAULT_SECURITY_SCORE_MIN = 60


def _grade_from_score(score: float) -> str:
    if score >= 90:
        return "A"
    if score >= 80:
        return "B"
    if score >= 70:
        return "C"
    if score >= 60:
        return "D"
    return "F"


def compute_scores(
    payload: Dict[str, Any],
    *,
    p95_ms_max: int = DEFAULT_P95_MS_MAX,
    fail_rate_pct_max: float = DEFAULT_FAIL_RATE_PCT_MAX,
    security_score_min: int = DEFAULT_SECURITY_SCORE_MIN,
) -> Dict[str, Any]:
    """
    Returns: security_score (0-100), security_grade (A-F), stability_score (0-10),
    quality_gate ("PASSED" | "FAILED"), degradation_pct (optional), failure_reasons (list), insights (list).
    """
    out: Dict[str, Any] = {
        "security_score": None,
        "security_grade": None,
        "stability_score": None,
        "quality_gate": "PASSED",
        "degradation_pct": None,
        "failure_reasons": [],
        "insights": [],
    }
    run_type = payload.get("type") or ""

    if run_type == "functional":
        total = int(payload.get("count") or 0)
        failed = int(payload.get("failed") or 0)
        passed = int(payload.get("passed") or 0)
        out["stability_score"] = round(10.0 * passed / total, 1) if total else 0
        reasons = get_failure_reasons(
            payload, p95_ms_max=p95_ms_max, fail_rate_pct_max=fail_rate_pct_max, security_score_min=security_score_min
        )
        out["failure_reasons"] = reasons
        out["quality_gate"] = "FAILED" if reasons else "PASSED"

    elif run_type == "load":
        failed = int(payload.get("failed") or 0)
        samples = int(payload.get("samples") or 0)
        error_rate = float(payload.get("error_rate_pct") or 0)
        p95 = payload.get("p95_ms")
        out["stability_score"] = round(10.0 * (1.0 - error_rate / 100.0), 1) if samples else 0
        reasons = get_failure_reasons(
            payload, p95_ms_max=p95_ms_max, fail_rate_pct_max=fail_rate_pct_max, security_score_min=security_score_min
        )
        out["failure_reasons"] = reasons
        out["quality_gate"] = "FAILED" if reasons else "PASSED"

    elif run_type == "security":
        count = int(payload.get("count") or 0)
        https_ok = int(payload.get("https_ok") or 0)
        weak = int(payload.get("weak_or_missing") or 0)
        base = (100.0 * https_ok / count) if count else 0
        penalty = min(40, weak * 10)
        score = max(0, base - penalty)
        out["security_score"] = round(score, 0)
        out["security_grade"] = _grade_from_score(score)
        out["stability_score"] = round(10.0 * (1.0 - weak / max(count, 1)), 1)
        reasons = get_failure_reasons(payload, security_score_min=security_score_min)
        out["failure_reasons"] = reasons
        out["quality_gate"] = "FAILED" if reasons else "PASSED"

    elif run_type == "suite":
        api = payload.get("api") or {}
        load = payload.get("load") or {}
        sec = payload.get("security") or {}
        api_scores = compute_scores(
            api, p95_ms_max=p95_ms_max, fail_rate_pct_max=fail_rate_pct_max, security_score_min=security_score_min
        )
        load_scores = compute_scores(
            load, p95_ms_max=p95_ms_max, fail_rate_pct_max=fail_rate_pct_max, security_score_min=security_score_min
        )
        sec_scores = compute_scores(sec, security_score_min=security_score_min)
        out["security_score"] = sec_scores.get("security_score")
        out["security_grade"] = sec_scores.get("security_grade")
        st: List[float] = []
        if api_scores.get("stability_score") is not None:
            st.append(api_scores["stability_score"])
        if load_scores.get("stability_score") is not None:
            st.append(load_scores["stability_score"])
        out["stability_score"] = round(sum(st) / len(st), 1) if st else None
        reasons = get_failure_reasons(
            payload, p95_ms_max=p95_ms_max, fail_rate_pct_max=fail_rate_pct_max, security_score_min=security_score_min
        )
        out["failure_reasons"] = reasons
        out["quality_gate"] = "FAILED" if reasons else "PASSED"

    else:
        out["quality_gate"] = "PASSED"

    out["insights"] = generate_insights(payload)
    return out
