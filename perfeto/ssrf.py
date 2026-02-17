"""
SSRF protection: block private/internal URLs in production or when allowlist mode is enabled.
"""
from __future__ import annotations

import os
import re
from typing import Optional, Set
from urllib.parse import urlparse

# Private/reserved ranges and hostnames that must not be requested when SSRF protection is on
BLOCKED_NETWORKS = (
    "127.0.0.0/8",      # loopback
    "10.0.0.0/8",       # private
    "172.16.0.0/12",    # private
    "192.168.0.0/16",   # private
    "169.254.0.0/16",   # link-local
    "::1/128",          # IPv6 loopback
    "fc00::/7",         # IPv6 private
    "fe80::/10",        # IPv6 link-local
)

BLOCKED_HOSTNAMES = frozenset({
    "localhost", "localhost.localdomain", "ip6-localhost", "ip6-loopback",
    "0.0.0.0", "metadata", "metadata.google.internal",
    "169.254.169.254",  # cloud metadata
})

# When PERFETO_SSRF_ALLOWLIST=1 or PERFETO_ENV=production, only these hosts (or patterns) are allowed if set
ALLOWLIST_ENV = os.environ.get("PERFETO_SSRF_ALLOWLIST", "").strip()
ALLOWLIST_MODE = ALLOWLIST_ENV == "1" or os.environ.get("PERFETO_ENV", "").strip().lower() == "production"
ALLOWLIST_HOSTS: Optional[Set[str]] = None  # e.g. {"api.example.com", "*.example.com"}
_allowed_raw = os.environ.get("PERFETO_SSRF_ALLOWLIST_HOSTS", "").strip()
if _allowed_raw:
    ALLOWLIST_HOSTS = {h.strip().lower() for h in _allowed_raw.split(",") if h.strip()}


def _host_to_ip_blocks(host: str) -> list[tuple[int, int]]:
    """Return list of (start, end) IP ranges for a host if it's an IP. Otherwise empty."""
    # Simplified: only handle IPv4 dotted decimal
    if not re.match(r"^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$", host):
        return []
    parts = [int(p) for p in host.split(".")]
    if any(p < 0 or p > 255 for p in parts):
        return []
    ip = (parts[0] << 24) + (parts[1] << 16) + (parts[2] << 8) + parts[3]
    return [(ip, ip)]


def _in_blocked_network(host: str) -> bool:
    try:
        parts = [int(p) for p in host.split(".")]
        if len(parts) != 4 or any(p < 0 or p > 255 for p in parts):
            return False
        ip = (parts[0] << 24) + (parts[1] << 16) + (parts[2] << 8) + parts[3]
        # 127.0.0.0/8
        if (ip >> 24) == 127:
            return True
        # 10.0.0.0/8
        if (ip >> 24) == 10:
            return True
        # 172.16.0.0/12
        if (ip >> 24) == 172 and (ip >> 16) & 0xF0 == 0x10:
            return True
        # 192.168.0.0/16
        if (ip >> 24) == 192 and (ip >> 16) & 0xFF == 168:
            return True
        # 169.254.0.0/16
        if (ip >> 24) == 169 and (ip >> 16) & 0xFF == 254:
            return True
    except Exception:
        pass
    return False


def is_url_allowed(url: str, allow_private_in_dev: bool = True) -> tuple[bool, str]:
    """
    Return (True, "") if the URL is safe to request; (False, reason) otherwise.
    When ALLOWLIST_MODE is True, only PERFETO_SSRF_ALLOWLIST_HOSTS (if set) are allowed.
    """
    if not url or not url.strip():
        return False, "Empty URL"
    url = url.strip()
    try:
        parsed = urlparse(url)
    except Exception:
        return False, "Invalid URL"
    if not parsed.scheme or parsed.scheme.lower() not in ("http", "https"):
        return False, "Only HTTP and HTTPS are allowed"
    host = (parsed.hostname or "").lower()
    if not host:
        return False, "Missing host"

    # Block metadata and reserved hostnames
    if host in BLOCKED_HOSTNAMES:
        return False, "Blocked hostname (SSRF protection)"
    if host == "169.254.169.254" or host.startswith("metadata"):
        return False, "Blocked hostname (SSRF protection)"

    # Block private IP ranges when in production or allowlist mode
    if _in_blocked_network(host):
        if not allow_private_in_dev or ALLOWLIST_MODE:
            return False, "Private/internal addresses are not allowed (SSRF protection)"
        # In dev, allow private IPs unless allowlist is explicitly on
        if ALLOWLIST_ENV == "1":
            return False, "Private addresses blocked when allowlist is enabled"

    # Allowlist mode: if ALLOWLIST_HOSTS is set, only those hosts are allowed
    if ALLOWLIST_MODE and ALLOWLIST_HOSTS:
        match = False
        for allowed in ALLOWLIST_HOSTS:
            if allowed.startswith("*."):
                suffix = allowed[1:]
                if host == suffix or host.endswith(suffix):
                    match = True
                    break
            elif host == allowed:
                match = True
                break
        if not match:
            return False, "Host not in allowlist (SSRF allowlist mode)"

    return True, ""
