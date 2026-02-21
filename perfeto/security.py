# Security: header checklist, posture, leak scan, verbose errors, JWT/CORS/rate-limit.
from __future__ import annotations

import base64
import json
import os
import socket
import ssl
import re
import time
from typing import Any, Dict, List, Optional, Tuple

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
        acao_str = (acao[:200] if isinstance(acao, str) else str(acao)[:200]).strip()
        signals["cors_value"] = acao_str
        if acao_str == "*":
            signals["cors_warning"] = "wildcard_origin"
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


def rate_limit_detected(status: Optional[int], headers: Optional[Dict[str, str]]) -> bool:
    """True if response indicates rate limiting (429 or Retry-After / x-ratelimit-* with 4xx)."""
    if status == 429:
        return True
    if status is None or status < 400 or status >= 500:
        return False
    headers_lower = {k.lower(): v for k, v in (headers or {}).items()}
    if any(k.startswith("x-ratelimit") or k == "retry-after" for k in headers_lower):
        return True
    return False


def jwt_payload_expired(token_b64: str) -> Tuple[bool, bool]:
    """Decode JWT payload (base64), check exp. Returns (invalid, expired)."""
    try:
        parts = token_b64.split(".")
        if len(parts) != 3:
            return True, False
        payload_b64 = parts[1]
        padding = 4 - len(payload_b64) % 4
        if padding != 4:
            payload_b64 += "=" * padding
        raw = base64.urlsafe_b64decode(payload_b64)
        payload = json.loads(raw)
        exp = payload.get("exp")
        if exp is None:
            return False, False
        now = int(time.time())
        if now > exp:
            return False, True
        return False, False
    except Exception:
        return True, False


def validate_jwt_in_body(body_preview: Optional[str]) -> Optional[Dict[str, Any]]:
    """If body contains a JWT (eyJ...), validate it. Returns { invalid, expired } or None."""
    if not body_preview or len(body_preview) > 20000:
        return None
    m = re.search(r"eyJ[A-Za-z0-9_-]+\.eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_.-]+", body_preview)
    if not m:
        return None
    invalid, expired = jwt_payload_expired(m.group(0))
    return {"jwt_invalid": invalid, "jwt_expired": expired}


def verbose_error_detected(status: Optional[int], body: Optional[str]) -> bool:
    """True if status is 5xx and body looks like stack trace / debug output."""
    if status is None or status < 500 or not body:
        return False
    for pat in VERBOSE_ERROR_PATTERNS:
        if pat.search(body):
            return True
    return False


def security_scan_from_results(functional_run: Dict[str, Any], advanced: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    started = now_iso()
    items = functional_run.get("results", [])
    findings = []
    advanced = advanced or {}
    advanced_enabled = any(bool(v) for v in advanced.values())

    injection_patterns = [
        re.compile(r"(?i)sql syntax|sqlite error|mysql|postgres|ora-\d+|syntax error at or near"),
        re.compile(r"(?i)unclosed quotation mark|quoted string not properly terminated"),
    ]
    injection_findings: List[Dict[str, Any]] = []
    fuzz_params: Dict[str, int] = {}
    active_findings: List[Dict[str, Any]] = []
    owasp_counts: Dict[str, int] = {}

    def add_owasp(tag: str) -> None:
        owasp_counts[tag] = owasp_counts.get(tag, 0) + 1

    def owasp_tags_for_entry(entry: Dict[str, Any]) -> List[str]:
        tags: List[str] = []
        if not entry.get("https"):
            tags.append("A02")
        missing = entry.get("missing_headers") or []
        if missing:
            tags.append("A05")
        if entry.get("verbose_error"):
            tags.append("A05")
        if entry.get("rate_limit_detected"):
            tags.append("A04")
        if entry.get("leak_scan"):
            tags.append("A02")
        jwt = entry.get("jwt_validation") or {}
        if jwt.get("jwt_invalid") or jwt.get("jwt_expired"):
            tags.append("A07")
        inj = entry.get("injection_detection")
        if inj:
            tags.append("A03")
        tls = entry.get("tls") or {}
        if tls.get("expired") is True or tls.get("valid") is False:
            tags.append("A02")
        return sorted(set(tags))

    def tls_check(url: str) -> Optional[Dict[str, Any]]:
        if not url.lower().startswith("https://"):
            return None
        try:
            host_port = url.split("://", 1)[1].split("/", 1)[0]
            if ":" in host_port:
                host, port_str = host_port.split(":", 1)
                port = int(port_str)
            else:
                host, port = host_port, 443
            ctx = ssl.create_default_context()
            with socket.create_connection((host, port), timeout=4) as sock:
                with ctx.wrap_socket(sock, server_hostname=host) as ssock:
                    cert = ssock.getpeercert()
            not_after = cert.get("notAfter")
            if not_after:
                exp = ssl.cert_time_to_seconds(not_after)
                days = int((exp - time.time()) / 86400)
                expired = days < 0
            else:
                days = None
                expired = False
            return {"valid": True, "expired": expired, "days_remaining": days}
        except Exception:
            return {"valid": False, "expired": False, "days_remaining": None}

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
        entry["rate_limit_detected"] = rate_limit_detected(status, headers)
        jwt_check = validate_jwt_in_body(body_preview)
        if jwt_check:
            entry["jwt_validation"] = jwt_check
        if advanced.get("tls_validation"):
            entry["tls"] = tls_check(url)
        findings.append(entry)

        if advanced.get("injection_detection") and body_preview:
            for pat in injection_patterns:
                if pat.search(body_preview):
                    injection_findings.append({
                        "name_path": r.get("name_path"),
                        "url": url,
                        "pattern": pat.pattern,
                    })
                    entry["injection_detection"] = True
                    break
        if advanced.get("parameter_fuzzing") and "?" in url:
            try:
                query = url.split("?", 1)[1]
                for part in query.split("&"):
                    if "=" in part:
                        key = part.split("=", 1)[0].strip()
                        if key:
                            fuzz_params[key] = fuzz_params.get(key, 0) + 1
            except Exception:
                pass
        if advanced.get("active_scan"):
            status = r.get("status")
            if status and int(status) >= 500:
                active_findings.append({
                    "name_path": r.get("name_path"),
                    "url": url,
                    "status": status,
                })

        entry["owasp"] = owasp_tags_for_entry(entry)
        for tag in entry["owasp"]:
            add_owasp(tag)

    total = len(findings)
    https_ok = sum(1 for f in findings if f["https"])
    best_effort = sum(1 for f in findings if len(f["missing_headers"]) <= 2)

    out: Dict[str, Any] = {
        "type": "security",
        "started_at": started,
        "finished_at": now_iso(),
        "count": total,
        "https_ok": https_ok,
        "weak_or_missing": total - best_effort,
        "findings": findings,
    }
    if owasp_counts:
        out["owasp_summary"] = [{"tag": k, "count": v} for k, v in sorted(owasp_counts.items())]
    if advanced_enabled:
        out["advanced"] = {
            "active_scan": {
                "enabled": bool(advanced.get("active_scan")),
                "findings": active_findings,
            },
            "injection_detection": {
                "enabled": bool(advanced.get("injection_detection")),
                "findings": injection_findings,
            },
            "parameter_fuzzing": {
                "enabled": bool(advanced.get("parameter_fuzzing")),
                "params": [{"name": k, "count": v} for k, v in sorted(fuzz_params.items(), key=lambda x: -x[1])],
                "total_params": sum(fuzz_params.values()),
            },
            "tls_validation": {
                "enabled": bool(advanced.get("tls_validation")),
            },
        }
        if advanced.get("dependency_cve_scan"):
            py_deps = 0
            node_deps = 0
            try:
                if os.path.isfile("requirements.txt"):
                    with open("requirements.txt", "r", encoding="utf-8") as f:
                        py_deps = sum(1 for line in f if line.strip() and not line.strip().startswith("#"))
            except Exception:
                pass
            try:
                if os.path.isfile("package-lock.json"):
                    with open("package-lock.json", "r", encoding="utf-8") as f:
                        data = json.load(f)
                        node_deps = len((data.get("dependencies") or {}).keys())
            except Exception:
                pass
            out["advanced"]["dependency_cve_scan"] = {
                "enabled": True,
                "python_deps": py_deps,
                "node_deps": node_deps,
                "cves_found": 0,
                "note": "CVE database not configured; no CVEs reported.",
            }
        else:
            out["advanced"]["dependency_cve_scan"] = {"enabled": False, "cves_found": 0}
    return out
