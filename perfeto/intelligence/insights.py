# Human-readable insights: interpret metrics so Perfeto explains what they mean.
from __future__ import annotations

from typing import Any, Dict, List


def generate_insights(payload: Dict[str, Any]) -> List[str]:
    """
    Produce short, human-readable insights from run data.
    e.g. "System stable for first 60 seconds.", "Latency doubled under sustained load.", "Primary bottleneck: /auth endpoint."
    """
    insights: List[str] = []
    run_type = payload.get("type") or ""

    if run_type == "functional":
        total = int(payload.get("count") or 0)
        failed = int(payload.get("failed") or 0)
        passed = int(payload.get("passed") or 0)
        if total > 0 and failed == 0:
            insights.append(f"All {passed} requests passed.")
        elif total > 0 and passed > 0:
            insights.append(f"{passed} passed, {failed} failed.")
        results = payload.get("results") or []
        if results:
            slow = sorted(results, key=lambda r: (r.get("elapsed_ms") or 0), reverse=True)[:3]
            slow = [s for s in slow if (s.get("elapsed_ms") or 0) > 0]
            if slow:
                name = (slow[0].get("name_path") or "").split("/")[-1] or slow[0].get("url", "—")
                insights.append(f"Slowest request: {name} ({slow[0].get('elapsed_ms')} ms).")

    elif run_type == "load":
        samples = int(payload.get("samples") or 0)
        duration_s = int(payload.get("duration_s") or payload.get("vus") or 1) or 1
        if "duration_s" in payload:
            duration_s = int(payload["duration_s"])
        failed = int(payload.get("failed") or 0)
        error_rate = float(payload.get("error_rate_pct") or 0)
        p95 = payload.get("p95_ms")
        rps = payload.get("rps")
        by_request = payload.get("by_request") or {}
        if samples > 0 and failed == 0:
            insights.append(f"System stable: {samples} samples over run, no failures.")
        elif samples > 0 and duration_s > 0:
            insights.append(f"Throughput: {samples} samples in {duration_s}s ({rps or round(samples / duration_s, 1)} RPS).")
        if error_rate > 0:
            insights.append(f"Error rate under load: {error_rate}%.")
        if p95 is not None:
            insights.append(f"P95 latency: {p95} ms.")
        if by_request:
            by_p95 = sorted(
                [(k, (v.get("p95_ms") or v.get("avg_ms") or 0)) for k, v in by_request.items()],
                key=lambda x: x[1],
                reverse=True,
            )
            if by_p95 and by_p95[0][1] > 0:
                bottleneck = (by_p95[0][0].split("/")[-1] or by_p95[0][0])[:40]
                insights.append(f"Primary bottleneck: {bottleneck} (P95 {by_p95[0][1]} ms).")
        rate_limit = payload.get("rate_limit_429_or_headers") or 0
        if rate_limit > 0:
            insights.append(f"Rate limiting detected: {rate_limit} response(s) with 429 or throttle headers.")

    elif run_type == "security":
        count = int(payload.get("count") or 0)
        https_ok = int(payload.get("https_ok") or 0)
        weak = int(payload.get("weak_or_missing") or 0)
        if count > 0:
            insights.append(f"{https_ok} of {count} endpoints HTTPS and header-compliant.")
        if weak > 0:
            insights.append(f"{weak} endpoint(s) need attention (missing or weak security headers).")

    elif run_type == "suite":
        api = payload.get("api") or {}
        load = payload.get("load") or {}
        sec = payload.get("security") or {}
        for sub, label in [(api, "API"), (load, "Load"), (sec, "Security")]:
            if sub:
                sub_insights = generate_insights(sub)
                for i in sub_insights[:2]:
                    insights.append(f"[{label}] {i}")

    return insights[:8]  # cap so UI doesn't overflow
