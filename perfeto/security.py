# Security: header checklist, posture, leak scan, verbose errors.
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from perfeto.utils import now_iso

SEC_HEADERS = [
    "strict-transport-security",
    "content-security-policy",
    "x-frame-options",
    "x-content-type-options",
    "referrer-policy",
    "permissions-policy",
]

# Secrets / sensitive data patterns (heuristic; run on small bodies)
SECRET_PATTERNS = [
    (re.compile(r"(?i)api[_-]?key\s*[:=]\s*['\"]?[\w-]{20,}"), "api_key"),
    (re.compile(r"(?i)password\s*[:=]\s*['\"]?[^\s'\"]{8,}"), "password"),
    (re.compile(r"(?i)secret\s*[:=]\s*['\"]?[\w-]{16,}"), "secret"),
    (re.compile(r"(?i)bearer\s+[a-zA-Z0-9_.-]{20,}"), "bearer_token"),
    (re.compile(r"(?i)aws_access_key_id|aws_secret_access_key"), "aws_creds"),
    (re.compile(r"eyJ[A-Za-z0-9_-]+\.eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_.-]+"), "jwt"),
    (re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}"), "email"),
    (re.compile(r"\b(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3})\b"), "internal_ip"),
    (re.compile(r"(?i)at\s+\w+\.\w+\s*\([^)]*\)\s*(?:\n\s+at\s+|\n\s*Caused by:)|Traceback \(most recent call last\)|File \"[^\"]+\", line \d+"), "stack_trace"),
    (re.compile(r"\b(?:4[0-9]{12}(?:[0-9]{3})?|5[1-5][0-9]{14})\b"), "credit_card_like"),
]

# Verbose error / debug in 5xx bodies
VERBOSE_ERROR_PATTERNS = [
    re.compile(r"(?i)stack\s*trace|traceback|exception\s+in|at\s+\w+\.\w+\s*\("),
    re.compile(r"(?i)debug\s*(mode|info|trace)|php\s*notice|warning:\s*.+in\s+.+on\s+line"),
]


def posture_signals_from_headers(
    url: str, headers: Dict[str, str], body_preview: Optional[str] = None
) -> Dict[str, Any]:
    headers_lower = {k.lower(): v for k, v in (headers or {}).items()}
    signals: Dict[str, Any] = {
        "cors": None,
        "auth": None,
        "cache": None,
        "tls": url.strip().lower().startswith("https://"),
        "secrets_risk": None,
    }
    acao = headers_lower.get("access-control-allow-origin")
    if acao is not None:
        signals["cors"] = "present"
        signals["cors_value"] = (acao[:200] if isinstance(acao, str) else str(acao)[:200])
    else:
        signals["cors"] = "missing"
    www_auth = headers_lower.get("www-authenticate")
    x_auth = headers_lower.get("x-auth-type") or headers_lower.get("x-authenticated")
    signals["auth"] = "present" if (www_auth or x_auth) else "none"
    cc = headers_lower.get("cache-control")
    signals["cache"] = (cc[:200] if cc and isinstance(cc, str) else str(cc)[:200]) if cc else "missing"
    if body_preview and len(body_preview) < 20000:
        for pat, name in SECRET_PATTERNS:
            if pat.search(body_preview):
                signals["secrets_risk"] = name
                break
    return signals


def enrich_finding_with_posture(
    finding: Dict[str, Any], body_preview: Optional[str] = None
) -> Dict[str, Any]:
    headers = finding.get("response_headers") or finding.get("present_headers") or {}
    url = finding.get("url") or ""
    finding["posture"] = posture_signals_from_headers(url, headers, body_preview)
    return finding


def leak_scan(text: Optional[str], max_len: int = 20000) -> List[Dict[str, str]]:
    """Lightweight sensitive data leak scan. Returns list of { 'type': name, 'snippet': ... }."""
    if not text or len(text) > max_len:
        return []
    findings: List[Dict[str, str]] = []
    for pat, name in SECRET_PATTERNS:
        m = pat.search(text)
        if m:
            snippet = m.group(0)[:80] + "..." if len(m.group(0)) > 80 else m.group(0)
            findings.append({"type": name, "snippet": snippet})
    return findings


def verbose_error_detected(status: Optional[int], body: Optional[str]) -> bool:
    """True if status is 5xx and body looks like stack trace / debug output."""
    if status is None or status < 500 or not body:
        return False
    for pat in VERBOSE_ERROR_PATTERNS:
        if pat.search(body):
            return True
    return False


def security_scan_from_results(functional_run: Dict[str, Any]) -> Dict[str, Any]:
    started = now_iso()
    items = functional_run.get("results", [])
    findings = []

    for r in items:
        url = r.get("url") or ""
        headers = r.get("response_headers") or {}
        body_preview = r.get("body_preview")
        missing = [h for h in SEC_HEADERS if h not in headers]
        entry = {
            "name_path": r.get("name_path"),
            "url": url,
            "https": url.lower().startswith("https://"),
            "missing_headers": missing,
            "present_headers": {h: headers.get(h) for h in SEC_HEADERS if h in headers},
        }
        entry["posture"] = posture_signals_from_headers(url, headers, body_preview)
        entry["leak_scan"] = leak_scan(body_preview)
        status = r.get("status")
        entry["verbose_error"] = verbose_error_detected(status, body_preview)
        findings.append(entry)

    total = len(findings)
    https_ok = sum(1 for f in findings if f["https"])
    best_effort = sum(1 for f in findings if len(f["missing_headers"]) <= 2)

    return {
        "type": "security",
        "started_at": started,
        "finished_at": now_iso(),
        "count": total,
        "https_ok": https_ok,
        "weak_or_missing": total - best_effort,
        "findings": findings,
    }
