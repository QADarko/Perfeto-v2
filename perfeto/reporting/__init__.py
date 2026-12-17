"""
Reporting: save run JSON and generate standalone HTML reports.
Supports functional, load, security, single, and suite run types.
"""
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
    def sector_path(a0: float, a1: float) -> str:
        x1, y1 = polar(a0)
        x2, y2 = polar(a1)
        delta = max(0.0, a1 - a0)
        large = 1 if delta > 180 else 0
        return f'M {cx} {cy} L {x1:.2f} {y1:.2f} A {r} {r} 0 {large} 1 {x2:.2f} {y2:.2f} Z'

    # Build two explicit sectors to avoid arc artifacts from "background circle + overlay slice".
    start = 0.0
    passed_end = start + 360.0 * (passed / total)
    failed_end = start + 360.0
    passed_path = sector_path(start, passed_end)
    failed_path = sector_path(passed_end, failed_end)
    return (
        f'<svg width="{size}" height="{size}" viewBox="0 0 {size} {size}">'
        f'<path d="{failed_path}" fill="#f87171"/>'
        f'<path d="{passed_path}" fill="#34d399"/>'
        f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#ddd"/>'
        f'{center_label(passed_pct, passed, total)}'
        "</svg>"
    )


def svg_bar(labels: List[str], values: List[int], width: int = 820, height: int = 240) -> str:
    """Simple bar chart, tuned for dark 'intelligence' theme."""
    n = max(len(values), 1)
    maxv = max(max(values) if values else 1, 1)
    pad_l, pad_r, pad_t, pad_b = 24, 16, 18, 40
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b
    bar_w = max(int(plot_w / n) - 10, 8)
    bars = []
    ticks = []
    grid_lines = []
    # light horizontal grid lines to feel like a dashboard chart, not a plain SVG
    for i in range(5):
        y = pad_t + i * (plot_h / 4)
        grid_lines.append(
            f'<line x1="{pad_l}" y1="{y:.1f}" x2="{width-pad_r}" y2="{y:.1f}" '
            'stroke="rgba(148,163,184,0.25)" stroke-width="1" />'
        )
    for i, v in enumerate(values):
        x = pad_l + i * (plot_w / n) + 4
        h = int((v / maxv) * plot_h)
        y = pad_t + (plot_h - h)
        bars.append(
            f'<rect x="{x:.1f}" y="{y}" width="{bar_w}" height="{h}" '
            'rx="6" fill="url(#barGradient)" />'
        )
        if n <= 10 or i in (0, n - 1) or i % max(1, n // 6) == 0:
            lab = (labels[i] if i < len(labels) else "")[:18]
            ticks.append(
                f'<text x="{x + bar_w/2:.1f}" y="{height-14}" font-size="10" '
                'fill="#9ca3af" text-anchor="middle">'
                f"{html_escape(lab)}</text>"
            )
    return (
        f'<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}">'
        f'<defs><linearGradient id="barGradient" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0%" stop-color="#60a5fa"/><stop offset="100%" stop-color="#1d4ed8"/>'
        "</linearGradient></defs>"
        f'<rect x="0" y="0" width="{width}" height="{height}" fill="#020617"/>'
        f'{"".join(grid_lines)}'
        f'{"".join(bars)}'
        f'{"".join(ticks)}'
        "</svg>"
    )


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
    table = f"<table><tr><th>Request</th><th>HTTPS</th><th>Missing Security Headers</th></tr>{rows}</table>"
    if not sec.get("advanced"):
        return table
    issues = "".join(
        f"<tr><td>{html_escape(str(f.get('title')))}</td><td>{html_escape(str(f.get('name_path')))}</td><td>{html_escape(str(f.get('detail')))}</td></tr>"
        for check in sec["advanced"].values()
        for f in check.get("findings") or []
    )
    if not issues:
        return table + "<h3>Advanced checks</h3><p>No issues found.</p>"
    return table + f"<h3>Advanced checks</h3><table><tr><th>Issue</th><th>Where</th><th>Details</th></tr>{issues}</table>"


def render_single_headers_table(headers: Dict[str, Any]) -> str:
    rows = "".join(
        f"<tr><td>{html_escape(str(k))}</td><td>{html_escape(str(v))}</td></tr>"
        for k, v in (headers or {}).items()
    )
    return f"<table><tr><th>Header</th><th>Value</th></tr>{rows}</table>"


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
    number = 1
    while True:
        base = f"{safe}_{stamp}" + (f"-{number}" if number > 1 else "")
        json_path = os.path.join(reports_dir, base + ".json")
        try:
            open(json_path, "x").close()  # claims the name: another run may have finished in the same second
            break
        except FileExistsError:
            number += 1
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
    elif run_type == "single":
        headers = data.get("headers") or {}
        body_preview = html_escape(str(data.get("body_preview") or ""))
        err = data.get("error") or ""
        err_html = f"<p><strong>Error:</strong> {html_escape(str(err))}</p>" if err else ""
        headers_html = render_single_headers_table(headers) if headers else "<p>No response headers.</p>"
        details_html = (
            f"<h2>Request</h2>"
            f"<p><strong>URL:</strong> {html_escape(str(data.get('url') or ''))}</p>"
            f"{err_html}"
            f"<h2>Response headers</h2>{headers_html}"
            f"<h2>Response body (preview)</h2><pre>{body_preview or ''}</pre>"
        )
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
    elif run_type == "single":
        status = data.get("status")
        elapsed = data.get("elapsed_ms")
        ok = bool(data.get("ok"))
        summary_block = (
            f"<div class=\"cards\">"
            f"<div class=\"card\"><div class=\"k\">Result</div><div class=\"v\">{'PASSED' if ok else 'FAILED'}</div></div>"
            f"<div class=\"card\"><div class=\"k\">Method</div><div class=\"v\">{html_escape(str(data.get('method') or 'GET'))}</div></div>"
            f"<div class=\"card\"><div class=\"k\">Status</div><div class=\"v\">{html_escape(str(status))}</div></div>"
            f"<div class=\"card\"><div class=\"k\">Elapsed</div><div class=\"v\">{html_escape(str(elapsed))} ms</div></div>"
            f"</div>"
        )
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
        pie_html = svg_pie(p, f)
        results = data.get("results") or []
        if results:
            labels = [html_escape((r.get("name_path") or "").split("/")[-1] or "—")[:18] for r in results]
            values = [int(r.get("elapsed_ms") or 0) for r in results]
            bar_html = svg_bar(labels, values)
    elif run_type == "load":
        samples = int(data.get("samples") or 0)
        failed_n = int(data.get("failed") or 0)
        passed_n = max(0, samples - failed_n)
        pie_html = svg_pie(passed_n, failed_n)
        by_request = data.get("by_request") or {}
        if by_request:
            labels = [html_escape((k or "").split("/")[-1] or "—")[:18] for k in by_request]
            values = [int((by_request[k].get("p95_ms") or by_request[k].get("avg_ms") or 0)) for k in by_request]
            bar_html = svg_bar(labels, values)
    elif run_type == "security":
        findings = data.get("findings") or []
        total_f = max(len(findings), 1)
        compliant = sum(1 for f in findings if (f.get("https") or f.get("https_ok")) and not (f.get("missing_headers") or []))
        pie_html = svg_pie(compliant, total_f - compliant)
        if findings:
            labels = [html_escape((f.get("name_path") or "—").split("/")[-1])[:18] for f in findings]
            values = [max(0, 100 - 15 * len(f.get("missing_headers") or [])) if (f.get("https") or f.get("https_ok")) else 0 for f in findings]
            bar_html = svg_bar(labels, values)
    elif run_type == "suite":
        api, load = data.get("api") or {}, data.get("load") or {}
        ap, af = int(api.get("passed") or 0), int(api.get("failed") or 0)
        lp = int(load.get("samples") or 0) - int(load.get("failed") or 0)
        lf = int(load.get("failed") or 0)
        pie_html = svg_pie(ap + lp, af + lf)
        results = api.get("results") or []
        if results:
            labels = [html_escape((r.get("name_path") or "").split("/")[-1] or "—")[:18] for r in results]
            values = [int(r.get("elapsed_ms") or 0) for r in results]
            bar_html = svg_bar(labels, values)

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
:root {{ --bg: #020617; --panel: #020617; --panel2: #020617; --text: #e2e8f0; --muted: #64748b; --border: #1f2937; --shadow: 0 18px 60px rgba(15,23,42,0.85); --ok: #22c55e; --bad: #f97373; --warn: #facc15; --accent: #38bdf8; --tableRow: rgba(15,23,42,0.85); }}
[data-theme="light"] {{ --bg: #f8fafc; --panel: #ffffff; --panel2: #f9fafb; --text: #0f172a; --muted: #64748b; --border: #e5e7eb; --shadow: 0 18px 60px rgba(15,23,42,0.18); --ok: #16a34a; --bad: #dc2626; --warn: #d97706; --tableRow: rgba(15,23,42,0.03); }}
body {{ margin: 0; font-family: system-ui, -apple-system, BlinkMacSystemFont, "Inter", "Segoe UI", sans-serif; background: radial-gradient(ellipse 130% 90% at 50% -20%, rgba(56,189,248,0.1), transparent 55%), radial-gradient(ellipse 90% 70% at 100% 40%, rgba(34,197,94,0.12), transparent 55%), var(--bg); color: var(--text); }}
.container {{ max-width: 1180px; margin: 0 auto; padding: 28px 20px 46px; }}
.header {{ display: flex; align-items: center; justify-content: space-between; gap: 18px; background: radial-gradient(circle at 0 0, rgba(56,189,248,0.28), transparent 55%), linear-gradient(135deg, rgba(15,23,42,0.96), rgba(2,6,23,0.96)); border-radius: 22px; padding: 18px 20px; box-shadow: var(--shadow); border: 1px solid rgba(148,163,184,0.22); }}
.brand {{ display: flex; align-items: center; gap: 14px; }}
.logo {{ height: 60px; width: auto; border-radius: 14px; box-shadow: 0 0 32px rgba(15,23,42,0.9); }}
.logo-fallback {{ height: 60px; padding: 0 16px; border-radius: 14px; border: 1px solid rgba(148,163,184,0.4); font-weight: 800; display: grid; place-items: center; background: radial-gradient(circle at 0 0, rgba(56,189,248,0.18), rgba(15,23,42,0.95)); }}
.title {{ margin: 0; font-size: 19px; letter-spacing: -0.02em; font-weight: 800; }}
.subtitle {{ margin-top: 4px; font-size: 12px; color: var(--muted); }}
.header-meta {{ margin-top: 6px; display: flex; flex-wrap: wrap; gap: 10px; font-size: 11px; color: var(--muted); }}
.header-meta span {{ padding: 4px 8px; border-radius: 999px; background: rgba(15,23,42,0.7); border: 1px solid rgba(148,163,184,0.35); }}
.badges {{ display: flex; flex-direction: column; align-items: flex-end; gap: 8px; }}
.badge-row {{ display: flex; gap: 8px; flex-wrap: wrap; justify-content: flex-end; }}
.badge {{ font-size: 11px; padding: 6px 11px; border-radius: 999px; border: 1px solid rgba(148,163,184,0.45); background: rgba(15,23,42,0.9); font-weight: 700; text-transform: uppercase; letter-spacing: 0.08em; }}
.badge.ok {{ border-color: rgba(34,197,94,0.6); color: var(--ok); background: radial-gradient(circle at 0 0, rgba(34,197,94,0.36), rgba(15,23,42,0.9)); }}
.badge.bad {{ border-color: rgba(248,113,113,0.6); color: var(--bad); background: radial-gradient(circle at 0 0, rgba(248,113,113,0.42), rgba(15,23,42,0.9)); }}
.badge.warn {{ border-color: rgba(250,204,21,0.7); color: var(--warn); background: radial-gradient(circle at 0 0, rgba(250,204,21,0.38), rgba(15,23,42,0.9)); }}
.status-label {{ font-size: 11px; text-transform: uppercase; letter-spacing: 0.14em; color: var(--muted); }}
.score-line {{ margin-top: 4px; font-size: 12px; color: var(--muted); text-align: right; max-width: 260px; }}
.score-reasons {{ margin-top: 8px; font-size: 12px; color: var(--bad); }}
.score-reasons ul {{ margin: 4px 0 0 18px; padding: 0; }}
.score-insights {{ margin-top: 8px; font-size: 12px; color: var(--muted); }}
.score-insights ul {{ margin: 4px 0 0 18px; padding: 0; }}
.layout-main {{ margin-top: 20px; display: grid; grid-template-columns: minmax(0, 2.1fr) minmax(0, 2.6fr); gap: 18px; align-items: stretch; }}
.layout-main__summary {{ background: radial-gradient(circle at 0 0, rgba(59,130,246,0.18), rgba(15,23,42,0.98)); border-radius: 20px; padding: 16px 18px; border: 1px solid rgba(148,163,184,0.32); box-shadow: var(--shadow); }}
.layout-main__charts {{ background: linear-gradient(150deg, rgba(15,23,42,0.98), rgba(2,6,23,0.98)); border-radius: 20px; padding: 14px 16px 16px; border: 1px solid rgba(30,64,175,0.55); box-shadow: var(--shadow); }}
.section-title {{ margin: 0 0 10px; font-size: 13px; text-transform: uppercase; letter-spacing: 0.16em; color: var(--muted); }}
.cards {{ margin-top: 4px; display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; }}
.card {{ border: 1px solid rgba(148,163,184,0.35); background: radial-gradient(circle at 0 0, rgba(148,163,184,0.16), rgba(15,23,42,0.96)); border-radius: 14px; padding: 10px 11px; box-shadow: 0 14px 40px rgba(15,23,42,0.8); position: relative; overflow: hidden; }}
.card::after {{ content: ""; position: absolute; inset: 0; background: radial-gradient(circle at 120% -20%, rgba(56,189,248,0.24), transparent 60%); opacity: 0.6; pointer-events: none; mix-blend-mode: screen; }}
.k {{ font-size: 11px; color: var(--muted); font-weight: 600; text-transform: uppercase; letter-spacing: 0.1em; }}
.v {{ margin-top: 4px; font-size: 24px; font-weight: 900; letter-spacing: -0.03em; }}
.v-sub {{ margin-top: 2px; font-size: 11px; color: var(--muted); }}
.charts-row {{ display: flex; flex-wrap: wrap; gap: 10px; align-items: stretch; }}
.charts-row .chart-box {{ flex: 1 1 260px; min-width: 240px; background: radial-gradient(circle at 0 0, rgba(15,23,42,0.9), rgba(15,23,42,0.98)); border-radius: 14px; border: 1px solid rgba(30,64,175,0.5); padding: 8px 10px; box-shadow: var(--shadow); }}
.charts-row svg {{ display: block; width: 100%; height: auto; }}
.layout-details {{ margin-top: 22px; background: rgba(15,23,42,0.96); border-radius: 20px; padding: 16px 18px 18px; border: 1px solid rgba(30,64,175,0.5); box-shadow: var(--shadow); }}
.layout-details h2 {{ margin-top: 0; }}
table {{ width: 100%; border-collapse: collapse; border-radius: 14px; overflow: hidden; margin-top: 10px; }}
th, td {{ padding: 10px 12px; border-bottom: 1px solid rgba(51,65,85,0.9); text-align: left; font-size: 13px; }}
th {{ color: var(--muted); font-weight: 800; background: rgba(15,23,42,0.96); text-transform: uppercase; letter-spacing: 0.08em; font-size: 11px; }}
tr:nth-child(even) td {{ background: rgba(15,23,42,0.9); }}
tr:nth-child(odd) td {{ background: rgba(15,23,42,0.96); }}
.footer {{ margin-top: 18px; color: var(--muted); font-size: 11px; text-align: center; }}
@media (max-width: 960px) {{ .header {{ flex-direction: column; align-items: flex-start; }} .badges {{ align-items: flex-start; }} .layout-main {{ grid-template-columns: minmax(0, 1fr); }} .cards {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }} }}
@media (max-width: 600px) {{ .cards {{ grid-template-columns: minmax(0, 1fr); }} .container {{ padding-inline: 14px; }} }}
</style>
</head>
<body>
<div class="container">
<div class="header">
  <div class="brand">
    {logo_html}
    <div>
      <h1 class="title">Perfeto Premium Report</h1>
      <div class="subtitle">API Runtime Intelligence · {meta}</div>
      <div class="header-meta">
        <span>Type: {html_escape(run_badge)}</span>
        <span>Status: {html_escape(status_text)}</span>
      </div>
    </div>
  </div>
  <div class="badges">
    <div class="badge-row">
      <span class="badge {status_class}">{html_escape(status_text)}</span>
      <span class="badge">{html_escape(run_badge)}</span>
    </div>
    {score_line}
  </div>
</div>
<div class="layout-main">
  <section class="layout-main__summary">
    <h2 class="section-title">Executive summary</h2>
    {summary_block}
  </section>
  <section class="layout-main__charts">
    <h2 class="section-title">Health & distribution</h2>
    <div class="charts-row">
      <div class="chart-box">{pie_html}</div>
      {f'<div class="chart-box">{bar_html}</div>' if bar_html else ''}
    </div>
  </section>
</div>
<section class="layout-details">
  <h2 class="section-title">Detailed results</h2>
  {details_html}
</section>
<div class="footer">Generated by Perfeto · Designed for DevOps dashboards</div>
</div>
</body>
</html>
"""
