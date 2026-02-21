from perfeto.intelligence.quality_gate import compute_security_score, get_failure_reasons
from perfeto.intelligence.scores import compute_scores


def test_compute_security_score_is_clamped():
    payload = {"type": "security", "count": 1, "https_ok": 5, "weak_or_missing": 5, "findings": []}
    score = compute_security_score(payload)
    assert 0.0 <= score <= 100.0


def test_suite_failure_reasons_are_metric_specific():
    payload = {
        "type": "suite",
        "api": {"type": "functional", "count": 10, "passed": 8, "failed": 2},
        "load": {"type": "load", "samples": 100, "failed": 0, "error_rate_pct": 8.0, "p95_ms": 3000},
        "security": {"type": "security", "count": 2, "https_ok": 1, "weak_or_missing": 1},
    }
    reasons = get_failure_reasons(payload, p95_ms_max=2000, fail_rate_pct_max=5.0, security_score_min=60)
    assert any(r.startswith("[API]") for r in reasons)
    assert any(r.startswith("[Load]") for r in reasons)
    assert any(r.startswith("[Security]") for r in reasons)


def test_load_stability_score_clamped_and_none_for_no_samples():
    high_error = {"type": "load", "samples": 10, "failed": 10, "error_rate_pct": 500.0, "p95_ms": 10000}
    out = compute_scores(high_error, p95_ms_max=2000)
    assert out["stability_score"] is not None
    assert 0.0 <= out["stability_score"] <= 1.0

    no_samples = {"type": "load", "samples": 0, "failed": 0, "error_rate_pct": 0.0}
    out2 = compute_scores(no_samples)
    assert out2["stability_score"] is None
