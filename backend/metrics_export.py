# Metrics export: Prometheus remote write (HTTP JSON) or OTLP.
# Disabled by default. Set PERFETO_METRICS_EXPORT_ENABLED=1 and type/url to enable.
from __future__ import annotations

import json
import logging
import os
import urllib.request
import urllib.error
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_EXPORT_ENABLED = os.environ.get("PERFETO_METRICS_EXPORT_ENABLED", "").strip().lower() in ("1", "true", "yes")
_EXPORT_TYPE = (os.environ.get("PERFETO_METRICS_EXPORT_TYPE", "http").strip().lower() or "http")
_EXPORT_URL = (os.environ.get("PERFETO_METRICS_EXPORT_URL", "").strip())
_EXPORT_HEADERS_JSON = os.environ.get("PERFETO_METRICS_EXPORT_HEADERS", "").strip()


def _parse_headers() -> Dict[str, str]:
    if not _EXPORT_HEADERS_JSON:
        return {}
    try:
        obj = json.loads(_EXPORT_HEADERS_JSON)
        return {str(k): str(v) for k, v in obj.items()}
    except Exception:
        return {}


def _iso_to_unix_nano(iso: Optional[str]) -> str:
    """Convert ISO8601 to Unix nanoseconds string for OTLP."""
    if not iso:
        return "0"
    try:
        from datetime import datetime
        # Support 'Z' and +00:00
        s = iso.replace("Z", "+00:00")
        dt = datetime.fromisoformat(s)
        ts = int(dt.timestamp() * 1_000_000_000)
        return str(ts)
    except Exception:
        return "0"


def _payload_to_metrics(payload: Dict[str, Any], run_id: str, workspace_id: str) -> tuple[List[Dict[str, Any]], int]:
    """
    Build list of metric points: [{ "name", "value", "labels" }, ...].
    Returns (list, timestamp_unix_ms for the run).
    """
    metrics: List[Dict[str, Any]] = []
    run_type = payload.get("type") or ""
    started_at = payload.get("started_at") or payload.get("finished_at")
    finished_at = payload.get("finished_at") or started_at
    ts_ms = 0
    if finished_at:
        try:
            from datetime import datetime
            s = (finished_at or "").replace("Z", "+00:00")
            ts_ms = int(datetime.fromisoformat(s).timestamp() * 1000)
        except Exception:
            pass
    labels = {"run_id": run_id or "", "workspace_id": workspace_id or "", "run_type": run_type}

    def add(name: str, value: float, extra_labels: Optional[Dict[str, str]] = None) -> None:
        m_labels = dict(labels)
        if extra_labels:
            m_labels.update(extra_labels)
        metrics.append({"name": name, "value": value, "labels": m_labels, "timestamp_ms": ts_ms})

    # Common
    failed = int(payload.get("failed") or 0)
    passed = int(payload.get("passed") or 0)
    total = failed + passed or 1
    add("perfeto_run_failed_total", float(failed))
    add("perfeto_run_passed_total", float(passed))
    add("perfeto_run_error_rate_pct", 100.0 * failed / total if total else 0)
    qg = payload.get("quality_gate") or {}
    add("perfeto_run_quality_gate_passed", 1.0 if qg.get("passed", True) else 0.0)

    if run_type == "functional":
        add("perfeto_run_count", float(payload.get("count") or 0))
        if payload.get("avg_ms") is not None:
            add("perfeto_run_avg_ms", float(payload["avg_ms"]))
        for p in ("p50_ms", "p75_ms", "p90_ms", "p95_ms", "p99_ms"):
            if payload.get(p) is not None:
                add(f"perfeto_run_{p.replace('_ms', '')}", float(payload[p]))
        cs = payload.get("checks_summary") or {}
        add("perfeto_run_checks_total", float(cs.get("total") or 0))
        add("perfeto_run_checks_passed", float(cs.get("passed") or 0))
        add("perfeto_run_checks_failed", float(cs.get("failed") or 0))

    elif run_type == "load":
        samples = int(payload.get("samples") or 0)
        add("perfeto_run_samples", float(samples))
        add("perfeto_run_rps", float(payload.get("rps") or payload.get("achieved_rps") or 0))
        add("perfeto_run_error_rate_pct", float(payload.get("error_rate_pct") or 0))
        if payload.get("avg_ms") is not None:
            add("perfeto_run_avg_ms", float(payload["avg_ms"]))
        for p in ("p50_ms", "p75_ms", "p90_ms", "p95_ms", "p99_ms"):
            if payload.get(p) is not None:
                add(f"perfeto_run_{p.replace('_ms', '')}", float(payload[p]))
        # Thresholds (same as quality gate)
        add("perfeto_run_quality_gate_passed", 1.0 if qg.get("passed", True) else 0.0)

    elif run_type == "security":
        add("perfeto_run_weak_or_missing", float(payload.get("weak_or_missing") or 0))
        add("perfeto_run_count", float(payload.get("count") or 0))

    elif run_type == "suite":
        for part, key in (("api", "functional"), ("load", "load"), ("security", "security")):
            sub = payload.get(part) or {}
            if not sub:
                continue
            pl = dict(labels)
            pl["suite_part"] = part
            add("perfeto_run_failed_total", float(sub.get("failed") or 0), {"suite_part": part})
            add("perfeto_run_passed_total", float(sub.get("passed") or 0), {"suite_part": part})
            if sub.get("p95_ms") is not None:
                add("perfeto_run_p95", float(sub["p95_ms"]), {"suite_part": part})
            if sub.get("rps") is not None:
                add("perfeto_run_rps", float(sub["rps"]), {"suite_part": part})
            if sub.get("error_rate_pct") is not None:
                add("perfeto_run_error_rate_pct", float(sub["error_rate_pct"]), {"suite_part": part})

    return metrics, ts_ms


def _export_http(metrics: List[Dict[str, Any]], url: str, headers: Dict[str, str]) -> None:
    """POST JSON body: { "metrics": [...], "timestamp_ms": ... } (generic HTTP exporter)."""
    if not url:
        return
    body = json.dumps({"metrics": metrics, "timestamp_ms": metrics[0].get("timestamp_ms", 0) if metrics else 0}).encode("utf-8")
    req = urllib.request.Request(url, data=body, method="POST", headers={**headers, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            if r.status >= 400:
                logger.warning("metrics_export http status=%s url=%s", r.status, url)
    except urllib.error.URLError as e:
        logger.warning("metrics_export http error url=%s err=%s", url, e)
    except Exception as e:
        logger.warning("metrics_export http error url=%s err=%s", url, e)


def _export_otlp(metrics: List[Dict[str, Any]], ts_ms: int, run_id: str, workspace_id: str, url: str, headers: Dict[str, str]) -> None:
    """POST OTLP/HTTP JSON to /v1/metrics (OpenTelemetry)."""
    if not url:
        return
    ts_nano = str(ts_ms * 1_000_000) if ts_ms else "0"
    attrs = [
        {"key": "run_id", "value": {"stringValue": run_id or ""}},
        {"key": "workspace_id", "value": {"stringValue": workspace_id or ""}},
    ]
    data_points: List[Dict[str, Any]] = []
    for m in metrics:
        data_points.append({
            "attributes": [{"key": k, "value": {"stringValue": str(v)}} for k, v in (m.get("labels") or {}).items()],
            "asDouble": m.get("value", 0),
            "timeUnixNano": ts_nano,
        })
    # OTLP allows multiple metrics per request; we send one Gauge per metric name (last value wins per label set).
    # Group by name and send one Metric per name with multiple dataPoints (one per label set).
    by_name: Dict[str, List[Dict[str, Any]]] = {}
    for m in metrics:
        name = m.get("name") or "perfeto_metric"
        by_name.setdefault(name, []).append(m)
    otlp_metrics: List[Dict[str, Any]] = []
    for name, points in by_name.items():
        dp_list = [
            {
                "attributes": [{"key": k, "value": {"stringValue": str(v)}} for k, v in (p.get("labels") or {}).items()],
                "asDouble": p.get("value", 0),
                "timeUnixNano": ts_nano,
            }
            for p in points
        ]
        otlp_metrics.append({
            "name": name,
            "gauge": {"dataPoints": dp_list},
        })
    payload = {
        "resourceMetrics": [{
            "resource": {"attributes": attrs},
            "scopeMetrics": [{
                "scope": {"name": "perfeto"},
                "metrics": otlp_metrics,
            }],
        }]
    }
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=body, method="POST", headers={**headers, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            if r.status >= 400:
                logger.warning("metrics_export otlp status=%s url=%s", r.status, url)
    except urllib.error.URLError as e:
        logger.warning("metrics_export otlp error url=%s err=%s", url, e)
    except Exception as e:
        logger.warning("metrics_export otlp error url=%s err=%s", url, e)


def export_run_metrics(
    run_id: Optional[str],
    workspace_id: Optional[str],
    payload: Dict[str, Any],
) -> None:
    """Export run metrics to configured backend (Prom remote write style HTTP or OTLP). No-op if disabled or misconfigured."""
    if not _EXPORT_ENABLED or not _EXPORT_URL:
        return
    try:
        metrics, ts_ms = _payload_to_metrics(payload, run_id or "", workspace_id or "")
        if not metrics:
            return
        headers = _parse_headers()
        if _EXPORT_TYPE == "otlp":
            _export_otlp(metrics, ts_ms, run_id or "", workspace_id or "", _EXPORT_URL, headers)
        else:
            _export_http(metrics, _EXPORT_URL, headers)
    except Exception as e:
        logger.warning("metrics_export failed run_id=%s err=%s", run_id, e)
