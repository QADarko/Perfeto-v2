"""The Run tab's test types and advanced options, against a deliberately flawed server on this machine."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import pytest

from backend.tests.test_app import auth_headers, client, use_temp_db  # noqa: F401
from perfeto import probes
from perfeto.postman import RequestDef
from perfeto.runners import run_functional, run_load


class FlawedApi(BaseHTTPRequestHandler):
    def _answer(self):
        sent = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
        self.server.seen.append((self.command, self.path, dict(self.headers)))
        self.server.bodies.append(sent)
        url = urlsplit(self.path)
        value = parse_qs(url.query, keep_blank_values=True).get("id", ["1"])[0]
        if url.path == "/json":
            value = str(json.loads(sent)["user"]["id"])
        status, body = 200, {"id": value}
        if url.path == "/safe":
            if self.headers.get("Authorization") != "Bearer good":
                status, body = 401, {}
        elif self.command == "TRACE":
            status = 405
        elif url.path == "/fails":
            status = 500
        elif url.path == "/busy" and self.server.seen[1:]:
            status = 429
        elif "'" in value:
            status, body = 500, {"error": "You have an error in your SQL syntax"}
        elif not value.isdigit():
            status, body = 500, {"error": "boom"}
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("X-Powered-By", "Flawed/1.2.3")
        if self.headers.get("Origin") and url.path != "/safe":
            self.send_header("Access-Control-Allow-Origin", self.headers["Origin"])
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    do_GET = do_POST = do_DELETE = do_TRACE = _answer

    def log_message(self, *args):
        pass


@pytest.fixture
def api():
    server = ThreadingHTTPServer(("127.0.0.1", 0), FlawedApi)
    server.seen = []
    server.bodies = []
    server.url = f"http://127.0.0.1:{server.server_port}"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()


@pytest.fixture
def run(client, auth_headers, monkeypatch, tmp_path):  # noqa: F811
    """POST /api/run and return the response body."""
    import backend.app as app_module

    monkeypatch.setattr(app_module, "_check_run_limits", lambda *a: None)
    monkeypatch.setattr(app_module, "_get_allowed_load_domains", lambda: None)  # cached by other tests
    monkeypatch.setattr(app_module.workspaces, "get_reports_dir", lambda *a: str(tmp_path / "reports"))
    monkeypatch.setattr(app_module.workspaces, "get_schedules_file", lambda *a: str(tmp_path / "schedules.json"))

    def _run(expect=200, **body):
        r = client.post("/api/run", json=body, headers=auth_headers)
        assert r.status_code == expect, r.text
        return r.json()

    return _run


ALL_CHECKS = {
    "security_active_scan": True,
    "security_injection_detection": True,
    "security_parameter_fuzzing": True,
    "security_dependency_cve_scan": True,
    "security_tls_validation": True,
}


@pytest.mark.parametrize("mode,kind,parts", [
    ("api", "single", []),
    ("load", "load", []),
    ("security", "security", []),
    ("api+load", "suite", ["api", "load"]),
    ("api+security", "suite", ["api", "security"]),
    ("load+security", "suite", ["load", "security"]),
    ("api+load+security", "suite", ["api", "load", "security"]),
])
def test_manual_run_performs_the_selected_test_types(run, api, client, auth_headers, mode, kind, parts):  # noqa: F811
    out = run(scope="single", mode=mode, url=f"{api.url}/x", vus=2, duration=1)["payload"]
    assert out["type"] == kind
    assert [p for p in ("api", "load", "security") if p in out] == parts
    if "load" in mode:
        assert (out.get("load") or out)["samples"] > 2
        assert len(api.seen) > 2
    else:
        assert len(api.seen) == 1
    report = client.get("/api/reports", headers=auth_headers).json()[0]
    assert report["primary_collection"] == f"{api.url}/x"
    assert report["status"] in ("passed", "warning")


def test_advanced_security_finds_the_flaws(run, api):
    res = run(
        scope="single", mode="security", url=f"{api.url}/items?id=1", headers={"Authorization": "Bearer good"}, **ALL_CHECKS
    )
    sec = res["payload"]
    titles = {check: [f["title"] for f in result["findings"]] for check, result in sec["advanced"].items()}
    assert titles == {
        "active_scan": ["Works without sign-in", "Any website can read the response"],
        "injection_detection": ["Possible SQL injection"],
        "parameter_fuzzing": ["Unexpected input causes a server error"],
        "tls_validation": [],
        "dependency_cve_scan": ["Software version is visible"] * 2,  # Server and X-Powered-By
    }
    assert sec["advanced_issues"] == 6
    assert res["ui_status"] == "warning"
    assert {"A01", "A03"} <= set(sec["findings"][0]["owasp"])
    # Every request the report mentions was really sent, plus the normal one.
    assert sum(c.get("requests_sent", 0) for c in sec["advanced"].values()) == len(api.seen) - 1


def test_only_selected_security_checks_run(run, api):
    sec = run(scope="single", mode="security", url=f"{api.url}/items?id=1", security_parameter_fuzzing=True)["payload"]
    assert list(sec["advanced"]) == ["parameter_fuzzing"]


def test_safe_endpoint_has_no_active_findings(run, api):
    sec = run(
        scope="single", mode="security", url=f"{api.url}/safe?id=1", headers={"Authorization": "Bearer good"}, **ALL_CHECKS
    )["payload"]
    assert [sec["advanced"][c]["findings"] for c in ("active_scan", "injection_detection", "parameter_fuzzing")] == [[], [], []]


def test_requests_that_change_data_are_sent_once_and_never_probed(run, api):
    sec = run(scope="single", mode="security", method="DELETE", url=f"{api.url}/items?id=1", **ALL_CHECKS)["payload"]
    assert [(m, p) for m, p, _ in api.seen] == [("DELETE", "/items?id=1")]
    assert "could change data" in sec["advanced"]["injection_detection"]["skipped"][0]["reason"]


def test_probes_stop_when_rate_limited_or_at_the_limit(api, monkeypatch):
    def checks(path):
        reqs = [RequestDef(name_path=f"r{i}", method="GET", url=f"{api.url}{path}", headers={}, body=None) for i in range(2)]
        results = [{"status": 200, "url": r.url} for r in reqs]
        return probes.run_advanced_checks(reqs, {}, results, {"parameter_fuzzing": True}, 5)["parameter_fuzzing"]

    api.seen.append("a normal request")
    busy = checks("/busy?id=1")
    assert busy["requests_sent"] == 1 and "429" in busy["note"] and len(busy["skipped"]) == 1
    monkeypatch.setattr(probes, "MAX_PROBES", 1)
    assert "limit of 1" in checks("/x?id=1")["note"]


def test_ids_in_the_path_are_tested():
    url = "https://a.test/items/12/x?q=1"
    req = RequestDef(name_path="r", method="GET", url=url, headers={}, body=None)
    changed = [change(lambda v: v + "'")[0] for _, change in probes._inputs(req)]
    assert changed == ["https://a.test/items/12/x?q=1%27", "https://a.test/items/12%27/x?q=1"]


def test_write_requests_are_probed_after_opting_in(run, api):
    sec = run(
        scope="single", mode="security", method="POST", url=f"{api.url}/json", headers={"Content-Type": "application/json"},
        body='{"user": {"id": 1}, "name": "x"}', security_include_writes=True, **ALL_CHECKS,
    )["payload"]["advanced"]
    assert sec["injection_detection"]["findings"][0]["title"] == "Possible SQL injection"
    assert sec["injection_detection"]["findings"][0]["detail"].startswith("Body field user.id:")
    assert sec["parameter_fuzzing"]["findings"] and not sec["active_scan"]["skipped"]
    assert {m for m, _, _ in api.seen} == {"POST", "TRACE"}
    # Only one field differs from the original in each probe, and numbers stay numbers.
    assert json.loads(api.bodies[0]) == {"user": {"id": 1}, "name": "x"}
    assert {"user": {"id": 1}, "name": "x'"} in [json.loads(b) for b in api.bodies if b]


def test_form_fields_are_changed_one_by_one():
    headers = {"content-type": "application/x-www-form-urlencoded"}
    req = RequestDef(name_path="r", method="POST", url="https://a.test/x", headers=headers, body="a=1&b=2")
    assert [change(lambda v: "-1")[1] for _, change in probes._inputs(req)] == ["a=-1&b=2", "a=1&b=-1"]


def test_delete_is_never_sent_with_an_emptied_value(run, api):
    run(scope="single", mode="security", method="DELETE", url=f"{api.url}/items?id=1", security_parameter_fuzzing=True, security_include_writes=True)
    assert len(api.seen) > 1
    assert not [p for _, p, _ in api.seen if p.endswith("id=")]


def test_tls_problem_is_reported(monkeypatch):
    monkeypatch.setattr(probes, "_check_tls", lambda h, p: {"host": h, "valid": True, "expired": False, "days_remaining": 5, "error": None})
    out = probes._tls_validation([{"url": "https://a.test/1"}, {"url": "https://a.test/2"}])
    assert [f["detail"] for f in out["findings"]] == ["5 days left."]


def test_stages_run_in_order(run, api):
    load = run(scope="single", mode="load", url=f"{api.url}/x", stages=[{"duration_s": 1, "vus": 1}, {"duration_s": 1, "vus": 3}])["payload"]
    assert [(s["vus"], s["duration_s"]) for s in load["stages"]] == [(1, 1), (3, 1)]


def test_stress_raises_users_and_stops_on_errors(run, api):
    options = dict(scope="single", mode="load", vus=1, stress_mode=True, stress_step_vus=2, stress_step_duration_s=1, stress_max_duration_s=2)
    load = run(url=f"{api.url}/x", stress_error_rate_pct=5, **options)["payload"]
    assert [s["vus"] for s in load["stages"]] == [1, 3]
    assert load["stress"]["stopped_early"] is False
    load = run(url=f"{api.url}/fails", stress_error_rate_pct=5, **options)["payload"]
    assert load["stress"]["stopped_early"] is True
    assert len(load["stages"]) == 1 and load["duration_s"] == 1


def test_stress_never_exceeds_the_user_cap(monkeypatch):
    import perfeto.runners as runners

    monkeypatch.setattr(runners, "load_worker", lambda *a: (runners.time.sleep(0.05), {"name_path": "r", "ok": True, "elapsed_ms": 1})[1])
    req = RequestDef(name_path="r", method="GET", url="http://a.test", headers={}, body=None)
    stress = {"enabled": True, "step_vus": 20, "step_duration_s": 1, "max_duration_s": 3}
    assert [s["vus"] for s in run_load([req], {}, 5, 5, 1, stress=stress)["stages"]] == [5, 20, 20]


def test_sla_breach_warns_or_fails_the_run(run, api, client, auth_headers):  # noqa: F811
    options = dict(scope="single", mode="load", url=f"{api.url}/x", vus=1, duration=1)
    ok = run(sla_p95_ms_max=5000, sla_error_pct_max=1, auto_fail_on_threshold=True, **options)
    assert (ok["ui_status"], ok["payload"]["sla"]["breached"]) == ("passed", False)
    assert run(sla_p95_ms_max=-1, **options)["ui_status"] == "warning"
    failed = run(sla_p95_ms_max=-1, auto_fail_on_threshold=True, **options)
    assert failed["ui_status"] == "failed" and failed["payload"]["sla"]["breach_p95"] is True
    statuses = [r["status"] for r in client.get("/api/reports", headers=auth_headers).json()]
    assert "failed" in statuses


def test_unreachable_api_fails_the_security_test(run):
    assert run(scope="single", mode="security", url="http://127.0.0.1:1/x")["ui_status"] == "failed"


def test_schedule_keeps_the_options_and_runs_with_them(run, api, client, auth_headers, monkeypatch, tmp_path):  # noqa: F811
    import backend.app as app_module

    out = run(
        scope="collection", collection_name="Demo", mode="load+security", schedule_cron="0 9 * * 1-5", schedule_timezone="Europe/Skopje",
        vus=3, duration=7, security_active_scan=True, stress_mode=True,
    )["payload"]
    assert out["type"] == "scheduled" and out["next_run_at"]
    assert api.seen == []
    item = client.get("/api/schedules", headers=auth_headers).json()[0]
    assert item["run_type"] == "load+security" and item["timezone"] == "Europe/Skopje"
    assert item["run_options"]["vus"] == 3 and item["run_options"]["security_active_scan"] is True

    path = tmp_path / "schedules.json"
    stored = json.loads(path.read_text())
    stored[0]["next_run_at"] = "2026-01-01T00:00:00Z"
    path.write_text(json.dumps(stored))
    ran = []
    monkeypatch.setattr(app_module.backend_db, "workspace_list_all", lambda: [{"user_email": "admin@test.com", "workspace_id": "default"}])
    monkeypatch.setattr(app_module, "_run_tests_impl", lambda req, *a: ran.append(req) or app_module.RunResponse(ui_status="passed", payload={}))
    app_module._run_due_schedules()
    assert (ran[0].mode, ran[0].vus, ran[0].duration, ran[0].stress_mode, ran[0].security_active_scan) == ("load+security", 3, 7, True, True)


def test_manual_request_cannot_be_scheduled(run, api):
    detail = run(expect=400, scope="single", url=f"{api.url}/x", mode="load", schedule_cron="0 9 * * *")["detail"]
    assert "only available for collections" in detail
    assert api.seen == []


def test_agent_performs_the_same_tests(api):
    from agent.run_agent import run_job_locally

    out, status = run_job_locally(
        {"scope": "single", "mode": "api+security", "url": f"{api.url}/items?id=1", "security_injection_detection": True}, "", "", []
    )
    assert status == "warning"
    assert out["security"]["advanced"]["injection_detection"]["findings"]


def test_functional_results_line_up_with_requests(api):
    reqs = [RequestDef(name_path=str(i), method="GET", url=f"{api.url}/x", headers={}, body=None) for i in range(3)]
    assert [r["name_path"] for r in run_functional(reqs, {}, 5)["results"]] == ["0", "1", "2"]
