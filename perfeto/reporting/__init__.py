# Reporting: save run JSON, generate HTML report.
from __future__ import annotations

import os
import re
from typing import Any, Dict, List, Optional, Tuple

from perfeto.utils import get_workspace_paths, write_json, read_file_b64, ts_for_filename


def html_escape(s: str) -> str:
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def svg_pie(passed: int, failed: int, size: int = 160) -> str:
    import math
    passed = max(0, int(passed)) if isinstance(passed, (int, float)) else 0
    failed = max(0, int(failed)) if isinstance(failed, (int, float)) else 0
    total = max(passed + failed, 1)
    passed_pct = int(round(100.0 * passed / total))
    r = size // 2 - 6
    cx = cy = size // 2

    def polar(a_deg: float) -> Tuple[float, float]:
        a = math.radians(a_deg - 90)
        return (cx + r * math.cos(a), cy + r * math.sin(a))

    def center_label(pct: int, p: int, t: int) -> str:
        return f'<text x="{cx}" y="{cy-2}" text-anchor="middle" font-size="18" font-weight="800" fill="#111">{pct}%</text><text x="{cx}" y="{cy+16}" text-anchor="middle" font-size="11" font-weight="700" fill="#555">pass {p}/{t}</text>'

    if passed == 0:
        return f'<svg width="{size}" height="{size}" viewBox="0 0 {size} {size}"><circle cx="{cx}" cy="{cy}" r="{r}" fill="#f87171"/><circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#ddd"/>{center_label(0, 0, total)}</svg>'
    if failed == 0:
        return f'<svg width="{size}" height="{size}" viewBox="0 0 {size} {size}"><circle cx="{cx}" cy="{cy}" r="{r}" fill="#34d399"/><circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#ddd"/>{center_label(100, passed, total)}</svg>'
    passed_angle = 360.0 * (passed / total)
    x1, y1 = polar(0)
    x2, y2 = polar(passed_angle)
    large = 1 if passed_angle > 180 else 0
    return f'<svg width="{size}" height="{size}" viewBox="0 0 {size} {size}"><circle cx="{cx}" cy="{cy}" r="{r}" fill="#f87171"/><path d="M {cx} {cy} L {x1:.2f} {y1:.2f} A {r} {r} 0 {large} 1 {x2:.2f} {y2:.2f} Z" fill="#34d399"/><circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#ddd"/>{center_label(passed_pct, passed, total)}</svg>'


def svg_bar(labels: List[str], values: List[int], width: int = 820, height: int = 240) -> str:
    n = max(len(values), 1)
    maxv = max(max(values) if values else 1, 1)
    pad_l, pad_r, pad_t, pad_b = 12, 12, 12, 34
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b
    bar_w = max(int(plot_w / n) - 6, 6)
    bars = []
    ticks = []
    for i, v in enumerate(values):
        x = pad_l + i * (plot_w / n) + 3
        h = int((v / maxv) * plot_h)
        y = pad_t + (plot_h - h)
        bars.append(f'<rect x="{x:.1f}" y="{y}" width="{bar_w}" height="{h}" fill="#93c5fd"/>')
        if n <= 10 or i in (0, n - 1) or i % max(1, n // 6) == 0:
            lab = (labels[i] if i < len(labels) else "")[:18]
            ticks.append(f'<text x="{x:.1f}" y="{height-10}" font-size="10" fill="#555">{html_escape(lab)}</text>')
    return f'<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}"><rect x="0" y="0" width="{width}" height="{height}" fill="white"/>{chr(10).join(bars)}{chr(10).join(ticks)}</svg>'


def render_api_results_table(api: Dict[str, Any]) -> str:
    rows = "".join(
        f"<tr><td>{html_escape(r.get('name_path',''))}</td><td>{html_escape(r.get('method',''))}</td><td>{html_escape(str(r.get('status')))}</td><td>{html_escape(str(r.get('elapsed_ms')))}</td><td>{'OK' if r.get('ok') else 'FAIL'}</td><td>{html_escape(r.get('error') or '')}</td></tr>"
        for r in api.get("results", [])
    )
    return f"<table><tr><th>Request</th><th>Method</th><th>Status</th><th>ms</th><th>OK</th><th>Error</th></tr>{rows}</table>"


def render_load_by_request_table(load: Dict[str, Any]) -> str:
    by = load.get("by_request", {}) or {}
    rows = "".join(
        f"<tr><td>{html_escape(name)}</td><td>{html_escape(str(info.get('samples')))}</td><td>{html_escape(str(info.get('avg_ms')))}</td><td>{html_escape(str(info.get('p95_ms')))}</td><td>{html_escape(str(info.get('failed')))}</td></tr>"
        for name, info in by.items()
    )
    return f"<table><tr><th>Request</th><th>Samples</th><th>Avg ms</th><th>P95 ms</th><th>Failed</th></tr>{rows}</table>"


def render_security_findings_table(sec: Dict[str, Any]) -> str:
    findings = sec.get("findings", []) or []
    rows = "".join(
        f"<tr><td>{html_escape(f.get('name_path',''))}</td><td>{'Yes' if f.get('https') else 'No'}</td><td>{html_escape(', '.join(f.get('missing_headers') or []))}</td></tr>"
        for f in findings
    )
    return f"<table><tr><th>Request</th><th>HTTPS</th><th>Missing Security Headers</th></tr>{rows}</table>"


def save_run_and_report(
    run_data: Dict[str, Any],
    prefix: str,
    workspace_id: Optional[str] = None,
    reports_dir_abs: Optional[str] = None,
) -> Tuple[str, str]:
    if reports_dir_abs is not None:
        reports_dir = reports_dir_abs
    else:
        _, _, reports_dir = get_workspace_paths(workspace_id)
    os.makedirs(reports_dir, exist_ok=True)
    stamp = ts_for_filename()
    invalid = '<>:"/\\|?*'
    safe = prefix
    for ch in invalid:
        safe = safe.replace(ch, "_")
    safe = re.sub(r"[\x00-\x1f]", "_", safe).rstrip(" .")
    base = f"{safe}_{stamp}"
    json_path = os.path.join(reports_dir, base + ".json")
    html_path = os.path.join(reports_dir, base + ".html")
    write_json(json_path, run_data)
    html = generate_report(run_data)
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html)
    return json_path, html_path


def generate_report(data: Dict[str, Any]) -> str:
    run_type = data.get("type", "run")
    title = f"Perfeto Report - {run_type.upper()}"
    meta = f"{html_escape(data.get('started_at',''))} to {html_escape(data.get('finished_at',''))}"
    pie_html = ""
    bar_html = ""
    details_html = ""
    if run_type == "functional":
        details_html = f"<h2>Details</h2>{render_api_results_table(data)}"
    elif run_type == "load":
        details_html = f"<h2>Details</h2>{render_load_by_request_table(data)}"
    elif run_type == "security":
        details_html = f"<h2>Details</h2>{render_security_findings_table(data)}"
    elif run_type == "suite":
        api, load, sec = data.get("api") or {}, data.get("load") or {}, data.get("security") or {}
        details_html = f"<h2>API</h2>{render_api_results_table(api)}<h2>Load</h2>{render_load_by_request_table(load)}<h2>Security</h2>{render_security_findings_table(sec)}"

    if run_type == "functional":
        summary_block = f"<div class=\"cards\"><div class=\"card\"><div class=\"k\">Total</div><div class=\"v\">{data.get('count')}</div></div><div class=\"card\"><div class=\"k\">Passed</div><div class=\"v\">{data.get('passed')}</div></div><div class=\"card\"><div class=\"k\">Failed</div><div class=\"v\">{data.get('failed')}</div></div></div>"
    elif run_type == "load":
        duration_s = int(data.get("duration_s") or 0)
        samples = int(data.get("samples") or 0)
        rps = round(samples / duration_s, 2) if duration_s > 0 else 0
        summary_block = f"<div class=\"cards\"><div class=\"card\"><div class=\"k\">VUs</div><div class=\"v\">{data.get('vus')}</div></div><div class=\"card\"><div class=\"k\">Duration</div><div class=\"v\">{data.get('duration_s')}s</div></div><div class=\"card\"><div class=\"k\">Samples</div><div class=\"v\">{samples}</div></div><div class=\"card\"><div class=\"k\">RPS</div><div class=\"v\">{rps}</div></div><div class=\"card\"><div class=\"k\">P95</div><div class=\"v\">{data.get('p95_ms')} ms</div></div><div class=\"card\"><div class=\"k\">Failed</div><div class=\"v\">{data.get('failed')}</div></div></div>"
    elif run_type == "security":
        count, https_ok, weak = int(data.get("count") or 0), int(data.get("https_ok") or 0), int(data.get("weak_or_missing") or 0)
        summary_block = f"<div class=\"cards\"><div class=\"card\"><div class=\"k\">Endpoints</div><div class=\"v\">{count}</div></div><div class=\"card\"><div class=\"k\">HTTPS OK</div><div class=\"v\">{https_ok}</div></div><div class=\"card\"><div class=\"k\">Needs Attention</div><div class=\"v\">{weak}</div></div><div class=\"card\"><div class=\"k\">Headers Checked</div><div class=\"v\">6</div></div></div>"
    elif run_type == "suite":
        api, load, sec = data.get("api") or {}, data.get("load") or {}, data.get("security") or {}
        duration_s = int(load.get("duration_s") or 0)
        samples = int(load.get("samples") or 0)
        rps = round(samples / duration_s, 2) if duration_s > 0 else 0
        summary_block = f"<div class=\"cards\"><div class=\"card\"><div class=\"k\">API Passed</div><div class=\"v\">{api.get('passed')}</div></div><div class=\"card\"><div class=\"k\">API Failed</div><div class=\"v\">{api.get('failed')}</div></div><div class=\"card\"><div class=\"k\">Load Samples</div><div class=\"v\">{samples}</div></div><div class=\"card\"><div class=\"k\">Load RPS</div><div class=\"v\">{rps}</div></div><div class=\"card\"><div class=\"k\">Load P95</div><div class=\"v\">{load.get('p95_ms')} ms</div></div><div class=\"card\"><div class=\"k\">HTTPS OK</div><div class=\"v\">{sec.get('https_ok')}</div></div></div>"
    else:
        summary_block = f"<div class=\"cards\"><div class=\"card\"><div class=\"k\">Type</div><div class=\"v\">{html_escape(str(run_type))}</div></div></div>"

    # Charts: pie and bar for functional, load, security, suite
    if run_type == "functional":
        p, f = int(data.get("passed") or 0), int(data.get("failed") or 0)
        pie_html = f'<div class="chart-box">{svg_pie(p, f)}</div>'
        results = data.get("results") or []
        if results:
            labels = [html_escape((r.get("name_path") or "").split("/")[-1] or "—")[:18] for r in results]
            values = [int(r.get("elapsed_ms") or 0) for r in results]
            bar_html = f'<div class="chart-box">{svg_bar(labels, values)}</div>'
    elif run_type == "load":
        samples = int(data.get("samples") or 0)
        failed_n = int(data.get("failed") or 0)
        passed_n = max(0, samples - failed_n)
        pie_html = f'<div class="chart-box">{svg_pie(passed_n, failed_n)}</div>'
        by_request = data.get("by_request") or {}
        if by_request:
            labels = [html_escape((k or "").split("/")[-1] or "—")[:18] for k in by_request]
            values = [int((by_request[k].get("p95_ms") or by_request[k].get("avg_ms") or 0)) for k in by_request]
            bar_html = f'<div class="chart-box">{svg_bar(labels, values)}</div>'
    elif run_type == "security":
        findings = data.get("findings") or []
        total_f = max(len(findings), 1)
        compliant = sum(1 for f in findings if (f.get("https") or f.get("https_ok")) and not (f.get("missing_headers") or []))
        pie_html = f'<div class="chart-box">{svg_pie(compliant, total_f - compliant)}</div>'
        if findings:
            labels = [html_escape((f.get("name_path") or "—").split("/")[-1])[:18] for f in findings]
            values = [max(0, 100 - 15 * len(f.get("missing_headers") or [])) if (f.get("https") or f.get("https_ok")) else 0 for f in findings]
            bar_html = f'<div class="chart-box">{svg_bar(labels, values)}</div>'
    elif run_type == "suite":
        api, load = data.get("api") or {}, data.get("load") or {}
        ap, af = int(api.get("passed") or 0), int(api.get("failed") or 0)
        lp = int(load.get("samples") or 0) - int(load.get("failed") or 0)
        lf = int(load.get("failed") or 0)
        pie_html = f'<div class="chart-box">{svg_pie(ap + lp, af + lf)}</div>'
        results = api.get("results") or []
        if results:
            labels = [html_escape((r.get("name_path") or "").split("/")[-1] or "—")[:18] for r in results]
            values = [int(r.get("elapsed_ms") or 0) for r in results]
            bar_html = f'<div class="chart-box">{svg_bar(labels, values)}</div>'

    logo_b64 = read_file_b64(os.path.join("assets", "logo.png"))
    logo_html = f'<img class="logo" src="data:image/png;base64,{logo_b64}" alt="Perfeto logo" />' if logo_b64 else "<div class=\"logo-fallback\">Perfeto</div>"
    icon_b64 = read_file_b64(os.path.join("assets", "icon.png"))
    favicon_tag = f'<link rel="icon" type="image/png" href="data:image/png;base64,{icon_b64}">' if icon_b64 else ""

    if run_type == "functional":
        status_text = "PASSED" if int(data.get("failed", 0)) == 0 else "FAILED"
    elif run_type == "load":
        status_text = "PASSED" if int(data.get("failed", 0)) == 0 else "FAILED"
    elif run_type == "security":
        status_text = "OK" if int(data.get("https_ok", 0)) > 0 else "CHECK"
    elif run_type == "suite":
        api, load = data.get("api") or {}, data.get("load") or {}
        failed = int(api.get("failed", 0)) + int(load.get("failed", 0))
        status_text = "PASSED" if failed == 0 else "FAILED"
    else:
        status_text = "OK"
    status_class = "ok" if status_text in ("PASSED", "OK") else ("warn" if status_text == "CHECK" else "bad")
    run_badge = (run_type or "run").upper()

    scores = data.get("scores") or {}
    qg = scores.get("quality_gate") or status_text
    score_line = ""
    if scores:
        parts = [f"QUALITY GATE: {qg}"]
        if scores.get("security_score") is not None:
            parts.append(f"Security: {scores.get('security_score')}/100 ({scores.get('security_grade') or ''})")
        if scores.get("stability_score") is not None:
            parts.append(f"Stability: {scores.get('stability_score')}/10")
        score_line = f"<div class=\"score-line\">{' · '.join(parts)}</div>"
        failure_reasons = scores.get("failure_reasons") or []
        if failure_reasons:
            reasons_html = "".join(f"<li>{html_escape(r)}</li>" for r in failure_reasons)
            score_line += f"<div class=\"score-reasons\"><strong>Reasons for failure:</strong><ul>{reasons_html}</ul></div>"
        insights = scores.get("insights") or []
        if insights:
            insights_html = "".join(f"<li>{html_escape(i)}</li>" for i in insights)
            score_line += f"<div class=\"score-insights\"><strong>Insights:</strong><ul>{insights_html}</ul></div>"

    return f"""<!doctype html>
<html data-theme="dark">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>{html_escape(title)}</title>
{favicon_tag}
<style>
:root {{ --bg: #0b1220; --panel: #111827; --panel2: #1f2937; --text: #e6e9ef; --muted: #a8b0c0; --border: #1F2937; --shadow: 0 10px 30px rgba(0,0,0,0.35); --ok: #34d399; --bad: #f87171; --warn: #fbbf24; --accent: #1E4FD6; --tableRow: rgba(255,255,255,0.03); }}
[data-theme="light"] {{ --bg: #f7f8fb; --panel: #fff; --panel2: #f9fafb; --text: #101828; --muted: #667085; --border: #e5e7eb; --shadow: 0 12px 28px rgba(16,24,40,0.1); --ok: #059669; --bad: #dc2626; --warn: #d97706; --tableRow: rgba(16,24,40,0.03); }}
body {{ margin: 0; font-family: system-ui, sans-serif; background: var(--bg); color: var(--text); }}
.container {{ max-width: 1100px; margin: 0 auto; padding: 22px 18px 46px; }}
.header {{ display: flex; align-items: center; justify-content: space-between; gap: 16px; background: var(--panel); border: 1px solid var(--border); border-radius: 16px; padding: 16px; box-shadow: var(--shadow); }}
.brand {{ display: flex; align-items: center; gap: 12px; }}
.logo {{ height: 54px; width: auto; border-radius: 12px; }}
.logo-fallback {{ height: 54px; padding: 0 14px; border-radius: 12px; border: 1px solid var(--border); font-weight: 800; display: grid; place-items: center; }}
.title {{ margin: 0; font-size: 18px; font-weight: 800; }}
.subtitle {{ margin-top: 4px; font-size: 12px; color: var(--muted); }}
.badges {{ display: flex; gap: 10px; flex-wrap: wrap; }}
.badge {{ font-size: 12px; padding: 7px 10px; border-radius: 999px; border: 1px solid var(--border); background: rgba(255,255,255,0.04); font-weight: 700; }}
.badge.ok {{ border-color: rgba(52,211,153,0.35); color: var(--ok); }}
.badge.bad {{ border-color: rgba(248,113,113,0.35); color: var(--bad); }}
.badge.warn {{ border-color: rgba(251,191,36,0.35); color: var(--warn); }}
.score-line {{ margin-top: 8px; font-size: 13px; color: var(--muted); }}
.score-reasons {{ margin-top: 10px; font-size: 12px; color: var(--bad); }}
.score-reasons ul {{ margin: 4px 0 0 18px; padding: 0; }}
.score-insights {{ margin-top: 10px; font-size: 12px; color: var(--muted); }}
.score-insights ul {{ margin: 4px 0 0 18px; padding: 0; }}
.cards {{ margin-top: 14px; display: grid; grid-template-columns: repeat(12, 1fr); gap: 12px; }}
.card {{ grid-column: span 3; border: 1px solid var(--border); background: var(--panel); border-radius: 16px; padding: 14px; box-shadow: var(--shadow); }}
.k {{ font-size: 12px; color: var(--muted); font-weight: 700; }}
.v {{ margin-top: 6px; font-size: 22px; font-weight: 900; }}
h2 {{ margin: 22px 0 10px; font-size: 15px; }}
.charts {{ border: 1px solid var(--border); background: var(--panel); border-radius: 16px; padding: 14px; margin-top: 14px; }}
table {{ width: 100%; border-collapse: collapse; border: 1px solid var(--border); background: var(--panel); border-radius: 16px; overflow: hidden; box-shadow: var(--shadow); }}
th, td {{ padding: 12px; border-bottom: 1px solid var(--border); text-align: left; font-size: 13px; }}
th {{ color: var(--muted); font-weight: 800; background: rgba(255,255,255,0.03); }}
tr:nth-child(even) td {{ background: var(--tableRow); }}
.footer {{ margin-top: 14px; color: var(--muted); font-size: 12px; text-align: center; }}
@media (max-width: 980px) {{ .card {{ grid-column: span 6; }} }}
@media (max-width: 620px) {{ .card {{ grid-column: span 12; }} }}
</style>
</head>
<body>
<div class="container">
<div class="header">
<div class="brand">
{logo_html}
<div><h1 class="title">Perfeto Report</h1><div class="subtitle">API Runtime Intelligence Platform · {meta}</div>{score_line}</div>
</div>
<div class="badges">
<span class="badge">{html_escape(run_badge)}</span>
<span class="badge {status_class}">{html_escape(status_text)}</span>
</div>
</div>
{summary_block}
<h2>Charts</h2>
<div class="charts"><div class="chart-box">{pie_html}{bar_html}</div></div>
<h2>Details</h2>
{details_html}
<div class="footer">Generated by Perfeto</div>
</div>
</body>
</html>
"""
