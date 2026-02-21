# Metrics export, correlation view, and alerting

## Metrics export (Prometheus / OTLP)

Run metrics can be exported to a Prometheus-compatible endpoint or OTLP for correlation with system telemetry.

- **Disabled by default.** Set `PERFETO_METRICS_EXPORT_ENABLED=1` to enable.
- **Export types:**
  - **http** – POST a JSON body with metrics (name, value, labels, timestamp). Use with a custom receiver or bridge to Prometheus (e.g. Grafana Agent with a custom scrape or remote-write adapter).
  - **otlp** – OTLP/HTTP JSON to OpenTelemetry (e.g. `http://localhost:4318/v1/metrics`).

### Environment variables

| Variable | Description | Default |
|----------|-------------|---------|
| `PERFETO_METRICS_EXPORT_ENABLED` | Set to `1` or `true` to enable export | (disabled) |
| `PERFETO_METRICS_EXPORT_TYPE` | `http` or `otlp` | `http` |
| `PERFETO_METRICS_EXPORT_URL` | Full URL (e.g. OTLP: `http://localhost:4318/v1/metrics`) | (required when enabled) |
| `PERFETO_METRICS_EXPORT_HEADERS` | Optional JSON object of headers (e.g. `{"Authorization":"Bearer ..."}`) | (none) |

### Metrics and labels

- **Labels:** `run_id`, `workspace_id`, `run_type` (and for suite: `suite_part`).
- **Metrics include:** latency percentiles (`perfeto_run_p50`, `perfeto_run_p95`, etc.), `perfeto_run_rps`, `perfeto_run_error_rate_pct`, `perfeto_run_quality_gate_passed`, checks (passed/failed/total), samples, and per-suite-part metrics when type is `suite`.

---

## Correlation view (run ↔ metrics)

From a report, you can open a linked dashboard with the run’s time window so you can overlay Perfeto metrics (p95, error rate) with system metrics (CPU, DB latency, etc.).

- **Backend:** `GET /api/reports/{report_id}/summary` returns `started_at`, `finished_at`, `time_window_ts` (`from_ts`, `to_ts` in Unix ms), and `correlation_dashboard_url` when configured.
- **Configuration:** Set `PERFETO_CORRELATION_DASHBOARD_URL` to a URL template with placeholders:
  - `{report_id}` – report id
  - `{from_ts}` / `{to_ts}` or `{from}` / `{to}` – Unix time in milliseconds (for Grafana: `from` and `to` in URL).

**Example (Grafana):**

```bash
PERFETO_CORRELATION_DASHBOARD_URL="https://grafana.example.com/d/your-dashboard?from={from_ts}&to={to_ts}&var-run_id={report_id}"
```

- **UI:** When a report is selected and `correlation_dashboard_url` is present, an “Open in Dashboard” button appears; it opens the URL in a new tab with the run’s time range.

---

## Alerting on threshold breach

When a run fails the quality gate (thresholds), an alert can be sent to a webhook (e.g. Slack) and optionally to email.

- **Triggers:** Manual runs and scheduled runs (after thresholds are evaluated).
- **Routes:** Webhook (Slack incoming webhook or any POST endpoint), and optional email (logging only unless you add SMTP).

### Environment variables

| Variable | Description | Default |
|----------|-------------|---------|
| `PERFETO_ALERT_WEBHOOK_URL` | Webhook URL (e.g. Slack incoming webhook). POST body is JSON (Slack-style blocks when used with Slack). | (disabled) |
| `PERFETO_ALERT_EMAIL` | Optional email address for alerts (currently logged only; add SMTP for delivery). | (none) |

### Scheduler and report URL in alerts

For **scheduled** runs, the “View report” link in the alert uses `PERFETO_APP_BASE_URL` (e.g. `https://app.perfeto.example.com`). Set it so alerts from scheduled runs point to the correct report URL.

```bash
PERFETO_APP_BASE_URL="https://app.perfeto.example.com"
```

---

## Summary

1. **Metrics export:** Set `PERFETO_METRICS_EXPORT_ENABLED=1`, `PERFETO_METRICS_EXPORT_TYPE` (http/otlp), and `PERFETO_METRICS_EXPORT_URL`. Metrics include latency percentiles, RPS, error rate, checks, and quality gate; labels include `run_id` and `workspace_id`.
2. **Correlation:** Set `PERFETO_CORRELATION_DASHBOARD_URL` with `{from_ts}`/`{to_ts}` (and optionally `{report_id}`). Use “Open in Dashboard” on the report to open your Grafana (or other) dashboard for that run’s time window.
3. **Alerting:** Set `PERFETO_ALERT_WEBHOOK_URL` (e.g. Slack). Alerts fire when a run fails the quality gate (manual or scheduled). Set `PERFETO_APP_BASE_URL` so scheduled-run alert links work.
