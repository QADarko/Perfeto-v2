# HTTP client (stdlib) with SSRF protection.
from __future__ import annotations

import os
import time
import urllib.error
import urllib.request
from typing import Dict, Optional

import dataclasses


# How much of a response body is kept in run results and reports (characters).
SAVED_BODY_CHARS_SINGLE = 1_000_000
SAVED_BODY_CHARS_COLLECTION = 20_000  # per request: a collection run can hold hundreds


@dataclasses.dataclass
class HttpResult:
    ok: bool
    status: Optional[int]
    elapsed_ms: int
    headers: Dict[str, str]
    body_text: str
    error: Optional[str]


def private_addresses_allowed() -> bool:
    return os.environ.get("PERFETO_ENV", "").strip().lower() != "production"


def http_request(
    method: str,
    url: str,
    headers: Dict[str, str],
    body: Optional[str],
    timeout_s: int,
) -> HttpResult:
    try:
        from perfeto.ssrf import is_url_allowed
        ok, err = is_url_allowed(url, allow_private_in_dev=private_addresses_allowed())
        if not ok:
            return HttpResult(ok=False, status=None, elapsed_ms=0, headers={}, body_text="", error=err)
    except ImportError:
        pass

    start = time.perf_counter()
    req_body = body.encode("utf-8") if body is not None else None
    req = urllib.request.Request(url=url, data=req_body, headers=headers, method=method)

    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            raw = resp.read()
            elapsed_ms = int((time.perf_counter() - start) * 1000)
            resp_headers = {str(k).lower(): str(v) for k, v in resp.headers.items() if k is not None}
            text = raw.decode("utf-8", errors="replace")
            return HttpResult(ok=True, status=resp.status, elapsed_ms=elapsed_ms, headers=resp_headers, body_text=text, error=None)
    except urllib.error.HTTPError as e:
        try:
            text = e.read().decode("utf-8", errors="replace")
        except Exception:
            text = ""
        elapsed_ms = int((time.perf_counter() - start) * 1000)
        resp_headers = {str(k).lower(): str(v) for k, v in (e.headers or {}).items() if k is not None}
        return HttpResult(ok=False, status=getattr(e, "code", None), elapsed_ms=elapsed_ms, headers=resp_headers, body_text=text, error=f"HTTPError: {e}")
    except Exception as e:
        elapsed_ms = int((time.perf_counter() - start) * 1000)
        return HttpResult(ok=False, status=None, elapsed_ms=elapsed_ms, headers={}, body_text="", error=f"{type(e).__name__}: {e}")
