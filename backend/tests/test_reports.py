"""Saved reports: list, CI summary and JUnit, for runs against the flawed server on this machine."""
import xml.etree.ElementTree as ET

import pytest

from backend.tests.test_app import auth_headers, client, use_temp_db  # noqa: F401
from backend.tests.test_run_types import api, run  # noqa: F401


@pytest.fixture
def get(client, auth_headers):  # noqa: F811
    def _get(path):
        r = client.get(path, headers=auth_headers)
        assert r.status_code == 200, r.text
        return r.text if path.endswith(".xml") else r.json()

    return _get


def _manual(url, mode, **options):
    load = {"vus": 1, "duration": 1} if "load" in mode else {}
    return {"scope": "single", "method": "GET", "url": url, "mode": mode, **load, **options}


def _cases(xml):
    return [(c.get("classname"), c.find("failure") is None) for c in ET.fromstring(xml.split("\n", 1)[1]).iter("testcase")]


def test_runs_that_finish_in_the_same_second_are_all_kept(run, api, get, monkeypatch):  # noqa: F811
    monkeypatch.setattr("perfeto.reporting.ts_for_filename", lambda: "2026-01-01_00-00-00")
    ids = [run(**_manual(f"{api.url}/items?id={i}", "api"))["payload"]["report_id"] for i in (1, 2, 3)]
    assert len(set(ids)) == 3
    assert {r["id"] for r in get("/api/reports")} == set(ids)
    assert [get(f"/api/reports/{i}")["url"][-1] for i in ids] == ["1", "2", "3"]


@pytest.mark.parametrize("mode,parts", [("api+security", ["api", "security"]), ("load+security", ["load", "security"]), ("api", [])])
def test_list_names_the_tests_of_a_combined_run(run, api, get, mode, parts):  # noqa: F811
    run(**_manual(f"{api.url}/items?id=1", mode))
    assert get("/api/reports")[0]["parts"] == parts


@pytest.mark.parametrize("mode", ["api", "load", "api+load", "api+load+security"])
def test_failed_run_fails_in_ci(run, api, get, mode):  # noqa: F811
    report_id = run(**_manual(f"{api.url}/fails", mode))["payload"]["report_id"]
    summary = get(f"/api/reports/{report_id}/summary")
    assert summary["passed"] is False
    assert summary["totals"]["count"] >= 1 and summary["totals"]["failed"] == summary["totals"]["count"]
    assert summary["top_regressions"][0]["status"] == 500
    cases = _cases(get(f"/api/reports/{report_id}/junit.xml"))
    kinds = {"api": ["single"], "load": ["load"], "api+load": ["functional", "load"]}.get(mode, ["functional", "load", "security"])
    assert not any(ok for kind, ok in cases if kind != "security") and len([c for c in cases if c[0] != "quality_gate"]) == len(kinds)


@pytest.mark.parametrize("mode", ["api", "load", "api+load"])
def test_passed_run_passes_in_ci(run, api, get, mode):  # noqa: F811
    report_id = run(**_manual(f"{api.url}/items?id=1", mode))["payload"]["report_id"]
    assert get(f"/api/reports/{report_id}/summary")["passed"] is True
    cases = _cases(get(f"/api/reports/{report_id}/junit.xml"))
    assert cases and all(ok for _, ok in cases)


def test_security_issues_reach_ci(run, api, get):  # noqa: F811
    report_id = run(**_manual(f"{api.url}/items?id=1", "security", security_injection_detection=True))["payload"]["report_id"]
    summary = get(f"/api/reports/{report_id}/summary")
    assert summary["thresholds"]["passed"] is False and summary["thresholds"]["reasons"]
    assert _cases(get(f"/api/reports/{report_id}/junit.xml")) == [("security", False), ("quality_gate", False)]


def test_report_shows_the_same_result_as_the_run_after_auto_fail(run, api, get):  # noqa: F811
    limits = {"thresholds": {"rps_min": 10_000_000}, "auto_fail_on_threshold": True}
    result = run(**_manual(f"{api.url}/items?id=1", "load", **limits))
    assert result["ui_status"] == "failed"
    report_id = result["payload"]["report_id"]
    assert get("/api/reports")[0]["status"] == "failed"
    saved = get(f"/api/reports/{report_id}")
    assert saved["scores"]["quality_gate"] == "FAILED" and saved["scores"]["failure_reasons"]
    assert get(f"/api/reports/{report_id}/summary")["passed"] is False


def test_unusual_files_do_not_break_the_list(run, api, get, tmp_path):  # noqa: F811
    run(**_manual(f"{api.url}/items?id=1", "api"))
    folder = tmp_path / "reports"
    (folder / "list.json").write_text("[1, 2]")
    (folder / "cut.json").write_text('{"type": "load", "sta')
    (folder / "odd.json").write_text('{"type": "load", "started_at": 5, "failed": null, "by_request": null}')
    assert {r["id"] for r in get("/api/reports")} >= {"odd"}
    assert len(get("/api/reports")) == 2
    get("/api/trends")
    get("/api/dashboard/stats")
    get("/api/reports/odd/summary")
    get("/api/reports/odd/junit.xml")
