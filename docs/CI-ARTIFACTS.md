# CI artifacts and gates

## Run outcome and exit code

- **POST /api/run** returns `passed: true | false` in the response body. Use it for CLI/CI: exit 0 when `passed === true`, exit 1 when `passed === false`.
- When **auto_fail_on_threshold** is true and a threshold is breached, the run outcome is **FAIL** (`ui_status: "failed"`, `passed: false`).

## Thresholds (performance gates)

Send in the run request body:

- **auto_fail_on_threshold**: `true` to fail the run when any threshold is breached.
- **thresholds**: object with optional keys:
  - **p95_ms_max**, **p99_ms_max**, **avg_ms_max** (ms)
  - **error_rate_pct_max** (%)
  - **rps_min** (throughput minimum)
  - **per_endpoint**: array of `{ name_path, p95_ms_max?, p99_ms_max?, avg_ms_max?, error_rate_pct_max? }`

Or use top-level **sla_p95_ms_max** and **sla_error_pct_max** (mapped to the same gates).

## JSON summary

**GET /api/reports/{report_id}/summary**

- Query: **workspace_id**, **base_url** (optional; if set, response includes **report_url** for PR comments).
- Response: **report_id**, **type**, **totals** (count, passed, failed; for load: samples, error_rate_pct, rps, p95_ms, p99_ms), **checks** (total, passed, failed, by_type), **thresholds** (passed, reasons), **top_regressions**, **report_url**, **passed** (overall).

Use for merge/release gates and dashboards.

## JUnit XML

**GET /api/reports/{report_id}/junit.xml**

- Query: **workspace_id**.
- Response: JUnit XML (testsuites > testsuite > testcase). One testcase per request (API, security) or per endpoint (load), for every test in a combined run, plus one named "Quality gate". Failures reflect failed requests, issues found by the advanced security checks, or threshold breaches.

Use with Jenkins, GitLab JUnit reporter, or any CI that ingests JUnit XML.

## Stable report URL

- Report id is returned in the run payload as **report_id** (same as the stored report filename without `.json`).
- **Report URL** (for PR comments): `{base_url}/reports?selected={report_id}`. Get **report_url** from **GET /api/reports/{report_id}/summary?base_url=...**.
