"""Minimal tests for perfeto package (used by backend)."""
import pytest
import perfeto
from perfeto.jsonpath import jsonpath_get
from perfeto.assertions import parse_assertions, run_assertions, Assertion
from perfeto.http import HttpResult
from perfeto.security import posture_signals_from_headers, security_scan_from_results


def test_perfeto_constants():
    assert perfeto.DEFAULT_TIMEOUT_S == 30
    assert perfeto.MAX_VUS_CAP == 20
    assert perfeto.PERFETO_DIR == ".perfeto"


def test_perfeto_ssrf_allowed():
    ok, err = perfeto.ssrf.is_url_allowed("https://api.example.com/", allow_private_in_dev=True)
    assert ok is True
    assert err == ""


def test_perfeto_ssrf_blocks_metadata():
    ok, err = perfeto.ssrf.is_url_allowed("http://169.254.169.254/", allow_private_in_dev=False)
    assert ok is False
    assert "SSRF" in err or "Blocked" in err or "169" in err


# ---------- jsonpath ----------
def test_jsonpath_get_dot():
    exists, val = jsonpath_get({"a": 1, "b": 2}, "$.a")
    assert exists is True
    assert val == 1


def test_jsonpath_get_nested():
    exists, val = jsonpath_get({"a": {"b": {"c": 42}}}, "$.a.b.c")
    assert exists is True
    assert val == 42


def test_jsonpath_get_index():
    exists, val = jsonpath_get({"x": [10, 20, 30]}, "$.x[1]")
    assert exists is True
    assert val == 20


def test_jsonpath_get_missing():
    exists, val = jsonpath_get({"a": 1}, "$.b")
    assert exists is False
    assert val is None


def test_jsonpath_get_invalid_prefix():
    exists, val = jsonpath_get({"a": 1}, "a.b")
    assert exists is False
    assert val is None


# ---------- assertions ----------
def test_parse_assertions_status_max_ms():
    out = parse_assertions("status=200; max_ms=800")
    assert len(out) == 2
    assert out[0].type == "status" and out[0].args["expected"] == 200
    assert out[1].type == "max_ms" and out[1].args["expected"] == 800


def test_parse_assertions_jsonpath():
    out = parse_assertions("jsonpath_exists=$.data.token; jsonpath_eq=$.id:123")
    assert len(out) == 2
    assert out[0].type == "jsonpath_exists" and out[0].args["path"] == "$.data.token"
    assert out[1].type == "jsonpath_eq" and out[1].args["path"] == "$.id" and out[1].args["expected"] == "123"


def test_run_assertions_status():
    res = HttpResult(ok=True, status=200, elapsed_ms=100, headers={}, body_text="", error=None)
    passed, details = run_assertions(res, [Assertion("status", {"expected": 200})])
    assert passed is True
    assert details[0]["ok"] is True


def test_run_assertions_status_fail():
    res = HttpResult(ok=True, status=404, elapsed_ms=100, headers={}, body_text="", error=None)
    passed, details = run_assertions(res, [Assertion("status", {"expected": 200})])
    assert passed is False
    assert details[0]["ok"] is False


def test_run_assertions_jsonpath_exists():
    res = HttpResult(ok=True, status=200, elapsed_ms=0, headers={}, body_text='{"data":{"token":"abc"}}', error=None)
    passed, details = run_assertions(res, [Assertion("jsonpath_exists", {"path": "$.data.token"})])
    assert passed is True


# ---------- security posture ----------
def test_posture_signals_https():
    signals = posture_signals_from_headers("https://api.example.com/", {})
    assert signals["tls"] is True


def test_posture_signals_http():
    signals = posture_signals_from_headers("http://api.example.com/", {})
    assert signals["tls"] is False


def test_security_scan_from_results_empty():
    out = security_scan_from_results({"results": []})
    assert out["type"] == "security"
    assert out["count"] == 0
    assert out["findings"] == []


# ---------- reporting: pie charts and HTML report ----------
from perfeto.reporting import svg_pie, svg_bar, generate_report


def test_svg_pie_all_passed():
    html = svg_pie(10, 0, size=160)
    assert "svg" in html and "34d399" in html
    assert "100" in html and "pass 10/10" in html


def test_svg_pie_all_failed():
    html = svg_pie(0, 5, size=160)
    assert "svg" in html and "f87171" in html
    assert "0%" in html and "pass 0/5" in html


def test_svg_pie_mixed():
    html = svg_pie(3, 2, size=160)
    assert "svg" in html
    assert "60%" in html or "40%" in html
    assert "pass 3/5" in html


def test_svg_pie_zero_zero():
    """Edge case: 0 passed, 0 failed -> total 1, show 0%."""
    html = svg_pie(0, 0, size=160)
    assert "svg" in html
    assert "pass 0/1" in html


def test_svg_pie_negative_clamped():
    """Negative values are clamped to 0."""
    html = svg_pie(-1, 2, size=160)
    assert "svg" in html
    assert "pass 0/2" in html


def test_svg_pie_large_numbers():
    html = svg_pie(10000, 10000, size=160)
    assert "svg" in html
    assert "50%" in html
    assert "pass 10000/20000" in html


def test_generate_report_functional_has_charts():
    data = {
        "type": "functional",
        "started_at": "2026-01-01T00:00:00",
        "finished_at": "2026-01-01T00:01:00",
        "passed": 2,
        "failed": 1,
        "count": 3,
        "results": [
            {"name_path": "A/req1", "method": "GET", "status": 200, "elapsed_ms": 50, "ok": True, "error": None},
            {"name_path": "A/req2", "method": "GET", "status": 200, "elapsed_ms": 100, "ok": True, "error": None},
            {"name_path": "A/req3", "method": "GET", "status": 500, "elapsed_ms": 200, "ok": False, "error": "err"},
        ],
    }
    html = generate_report(data)
    assert "chart-box" in html
    assert "svg" in html
    assert "Health" in html or "Executive summary" in html  # premium report layout
    assert "66%" in html or "67%" in html  # 2/3 passed


def test_generate_report_load_has_charts():
    data = {
        "type": "load",
        "started_at": "2026-01-01T00:00:00",
        "finished_at": "2026-01-01T00:01:00",
        "samples": 100,
        "failed": 10,
        "vus": 5,
        "duration_s": 30,
        "p95_ms": 120,
        "by_request": {"A/req1": {"samples": 50, "avg_ms": 80, "p95_ms": 100, "failed": 5}},
    }
    html = generate_report(data)
    assert "chart-box" in html
    assert "svg" in html


def test_generate_report_security_has_charts():
    data = {
        "type": "security",
        "started_at": "2026-01-01T00:00:00",
        "finished_at": "2026-01-01T00:01:00",
        "count": 2,
        "https_ok": 1,
        "weak_or_missing": 1,
        "findings": [
            {"name_path": "A/r1", "https": True, "missing_headers": []},
            {"name_path": "A/r2", "https": False, "missing_headers": ["x-frame-options"]},
        ],
    }
    html = generate_report(data)
    assert "chart-box" in html
    assert "svg" in html


def test_generate_report_suite_has_charts():
    data = {
        "type": "suite",
        "started_at": "2026-01-01T00:00:00",
        "finished_at": "2026-01-01T00:01:00",
        "api": {"passed": 2, "failed": 0, "results": [{"name_path": "A/x", "elapsed_ms": 10}]},
        "load": {"samples": 20, "failed": 0},
        "security": {},
    }
    html = generate_report(data)
    assert "chart-box" in html
    assert "svg" in html


def test_generate_report_suite_has_no_nested_chart_boxes():
    data = {
        "type": "suite",
        "started_at": "2026-01-01T00:00:00",
        "finished_at": "2026-01-01T00:01:00",
        "api": {"passed": 2, "failed": 0, "results": [{"name_path": "A/x", "elapsed_ms": 10}]},
        "load": {"samples": 20, "failed": 0},
        "security": {},
    }
    html = generate_report(data)
    assert '<div class="chart-box"><div class="chart-box">' not in html


# ---------- postman import ----------
def test_postman_import_inherits_auth():
    def req(name, **extra):
        return {"name": name, "request": {"method": "GET", "url": "https://a.test", **extra}}

    coll = {
        "auth": {"type": "bearer", "bearer": [{"key": "token", "value": "{{token}}"}]},
        "item": [
            req("inherits"),
            req("none", auth={"type": "noauth"}),
            req("explicit", header=[{"key": "authorization", "value": "Custom x"}]),
            req("v20", auth={"type": "basic", "basic": {"username": "u", "password": "p"}}),
            {
                "name": "folder",
                "auth": {"type": "apikey", "apikey": [{"key": "key", "value": "X-Api-Key"}, {"key": "value", "value": "k"}]},
                "item": [req("child")],
            },
        ],
    }
    headers = {r.name_path: r.headers for r in perfeto.parse_postman_collection(coll)}
    assert headers == {
        "inherits": {"Authorization": "Bearer {{token}}"},
        "none": {},
        "explicit": {"authorization": "Custom x"},
        "v20": {"Authorization": "Basic dTpw"},
        "folder/child": {"X-Api-Key": "k"},
    }


def test_postman_import_without_auth_adds_no_headers():
    coll = {"item": [{"name": "r", "request": {"method": "GET", "url": "https://a.test"}}]}
    assert perfeto.parse_postman_collection(coll)[0].headers == {}


def test_security_scan_still_checks_long_saved_bodies():
    def scan(body):
        run = {"results": [{"name_path": "A", "url": "https://a.test", "status": 500, "response_headers": {}, "body_preview": body}]}
        return security_scan_from_results(run)["findings"][0]

    short = "Traceback (most recent call last): boom"
    assert scan(short)["leak_scan"]
    assert scan(short + "x" * 50_000)["leak_scan"] == scan(short)["leak_scan"]
    assert scan(None)["verbose_error"] is False
