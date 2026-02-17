"""
Security posture signals beyond header checklist: CORS, auth, cache, TLS.
Used by security_scan_from_results to enrich findings.
"""
from __future__ import annotations

import re
from typing import Any, Dict, Optional


# Patterns that may indicate secrets in response body (heuristic; run only on small bodies)
SECRET_PATTERNS = [
    (re.compile(r"(?i)api[_-]?key\s*[:=]\s*['\"]?[\w-]{20,}"), "api_key"),
    (re.compile(r"(?i)password\s*[:=]\s*['\"]?[^\s'\"]{8,}"), "password"),
    (re.compile(r"(?i)secret\s*[:=]\s*['\"]?[\w-]{16,}"), "secret"),
    (re.compile(r"(?i)bearer\s+[a-zA-Z0-9_.-]{20,}"), "bearer_token"),
    (re.compile(r"(?i)aws_access_key_id|aws_secret_access_key"), "aws_creds"),
]


def posture_signals_from_headers(url: str, headers: Dict[str, str], body_preview: Optional[str] = None) -> Dict[str, Any]:
    """
    Derive posture signals from response headers (and optional body snippet).
    Returns dict: cors, auth, cache, tls, secrets_risk.
    """
    headers_lower = {k.lower(): v for k, v in (headers or {}).items()}
    signals: Dict[str, Any] = {
        "cors": None,
        "auth": None,
        "cache": None,
        "tls": url.strip().lower().startswith("https://"),
        "secrets_risk": None,
    }
    # CORS
    acao = headers_lower.get("access-control-allow-origin")
    if acao is not None:
        signals["cors"] = "present"
        signals["cors_value"] = acao[:200] if isinstance(acao, str) else str(acao)[:200]
    else:
        signals["cors"] = "missing"
    # Auth (WWW-Authenticate or X-Auth-*)
    www_auth = headers_lower.get("www-authenticate")
    x_auth = headers_lower.get("x-auth-type") or headers_lower.get("x-authenticated")
    if www_auth or x_auth:
        signals["auth"] = "present"
    else:
        signals["auth"] = "none"
    # Cache
    cc = headers_lower.get("cache-control")
    if cc:
        signals["cache"] = cc[:200] if isinstance(cc, str) else str(cc)[:200]
    else:
        signals["cache"] = "missing"
    # Secrets in body (heuristic)
    if body_preview and len(body_preview) < 20000:
        for pat, name in SECRET_PATTERNS:
            if pat.search(body_preview):
                signals["secrets_risk"] = name
                break
    return signals


def enrich_finding_with_posture(finding: Dict[str, Any], body_preview: Optional[str] = None) -> Dict[str, Any]:
    """Add posture signals to a security finding entry."""
    headers = finding.get("response_headers") or finding.get("present_headers") or {}
    url = finding.get("url") or ""
    signals = posture_signals_from_headers(url, headers, body_preview)
    finding["posture"] = signals
    return finding
