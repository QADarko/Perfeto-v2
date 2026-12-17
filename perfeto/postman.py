# Postman collection parsing and RequestDef.
from __future__ import annotations

import base64
import dataclasses
from typing import Any, Dict, List, Optional

from perfeto.utils import die


@dataclasses.dataclass
class RequestDef:
    name_path: str
    method: str
    url: str
    headers: Dict[str, str] = dataclasses.field(default_factory=dict)
    body: Optional[str] = None
    checks: Optional[List[Dict[str, Any]]] = None  # first-class checks: status, header_exists, jsonpath_exists, body_contains, etc.


def _auth_headers(auth: Any) -> Dict[str, str]:
    """
    Headers for a Postman "auth" block: bearer, basic, apikey (in header) and oauth2 (in header).
    Other types, and basic credentials holding {{variables}} (they cannot be base64 encoded yet), give none.
    """
    if not isinstance(auth, dict):
        return {}
    kind = auth.get("type")
    raw = auth.get(kind) if isinstance(kind, str) else None
    if isinstance(raw, list):  # v2.1: [{"key": ..., "value": ...}]
        params = {p.get("key"): p.get("value") for p in raw if isinstance(p, dict)}
    else:  # v2.0: plain object
        params = raw if isinstance(raw, dict) else {}

    def get(name: str) -> str:
        val = params.get(name)
        return "" if val is None else str(val)

    if kind == "bearer" and get("token"):
        return {"Authorization": f"Bearer {get('token')}"}
    if kind == "oauth2" and get("accessToken") and get("addTokenTo") != "queryParams":
        prefix = get("headerPrefix").strip() or "Bearer"
        return {"Authorization": f"{prefix} {get('accessToken')}"}
    if kind == "apikey" and get("key") and get("in") != "query":
        return {get("key"): get("value")}
    if kind == "basic":
        pair = f"{get('username')}:{get('password')}"
        if pair != ":" and "{{" not in pair:
            return {"Authorization": "Basic " + base64.b64encode(pair.encode("utf-8")).decode("ascii")}
    return {}


def parse_postman_collection(coll: Dict[str, Any]) -> List[RequestDef]:
    if "item" not in coll:
        die("Invalid Postman collection: missing 'item' root list")
    out: List[RequestDef] = []

    def walk(items: List[Dict[str, Any]], prefix: str = "", parent_auth: Any = None) -> None:
        for it in items:
            if not isinstance(it, dict):
                continue
            name = it.get("name", "Unnamed")
            path = f"{prefix}/{name}" if prefix else str(name)
            if "item" in it and isinstance(it["item"], list):
                walk(it["item"], path, it.get("auth") or parent_auth)
                continue
            req = it.get("request")
            if not isinstance(req, dict):
                continue
            method = str(req.get("method", "GET")).upper()
            url_val = req.get("url")
            url_raw = None
            if isinstance(url_val, str):
                url_raw = url_val
            elif isinstance(url_val, dict):
                url_raw = url_val.get("raw")
                if not url_raw:
                    host = url_val.get("host")
                    path_parts = url_val.get("path")
                    scheme = url_val.get("protocol") or "https"
                    if isinstance(host, list):
                        host = ".".join(host)
                    if isinstance(path_parts, list):
                        path_parts = "/".join(path_parts)
                    if host:
                        url_raw = f"{scheme}://{host}/{path_parts}" if path_parts else f"{scheme}://{host}"
            if not url_raw:
                url_raw = ""
            headers: Dict[str, str] = {}
            for h in req.get("header", []) or []:
                if isinstance(h, dict) and h.get("key") and not h.get("disabled"):
                    headers[str(h["key"])] = str(h.get("value", ""))
            # Auth is inherited request -> folder -> collection; "noauth" stops it. Explicit headers win.
            present = {k.lower() for k in headers}
            for k, v in _auth_headers(req.get("auth") or parent_auth).items():
                if k.lower() not in present:
                    headers[k] = v
            body = None
            b = req.get("body")
            if isinstance(b, dict) and not b.get("disabled"):
                if b.get("mode") == "raw":
                    body = b.get("raw")
                elif b.get("mode") == "urlencoded" and isinstance(b.get("urlencoded"), list):
                    pairs = [f"{p.get('key')}={p.get('value', '') or ''}" for p in b["urlencoded"] if not p.get("disabled") and p.get("key") is not None]
                    body = "&".join(pairs)
            out.append(RequestDef(name_path=path, method=method, url=url_raw, headers=headers, body=body))

    walk(coll["item"], parent_auth=coll.get("auth"))
    return out


def to_request_defs(coll: Dict[str, Any]) -> List[RequestDef]:
    """Load request list from either internal format (requests) or Postman (item)."""
    if "requests" in coll and isinstance(coll["requests"], list):
        out: List[RequestDef] = []
        for r in coll["requests"]:
            if not isinstance(r, dict):
                continue
            checks = r.get("checks")
            if not isinstance(checks, list):
                checks = None
            out.append(RequestDef(
                name_path=str(r.get("name_path", "")),
                method=str(r.get("method", "GET")).upper(),
                url=str(r.get("url", "")),
                headers=dict(r.get("headers") or {}),
                body=r.get("body") if r.get("body") is not None else None,
                checks=checks,
            ))
        return out
    return parse_postman_collection(coll)
