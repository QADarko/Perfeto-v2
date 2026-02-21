# Postman collection parsing and RequestDef.
from __future__ import annotations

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


def parse_postman_collection(coll: Dict[str, Any]) -> List[RequestDef]:
    if "item" not in coll:
        die("Invalid Postman collection: missing 'item' root list")
    out: List[RequestDef] = []

    def walk(items: List[Dict[str, Any]], prefix: str = "") -> None:
        for it in items:
            if not isinstance(it, dict):
                continue
            name = it.get("name", "Unnamed")
            path = f"{prefix}/{name}" if prefix else str(name)
            if "item" in it and isinstance(it["item"], list):
                walk(it["item"], path)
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
            body = None
            b = req.get("body")
            if isinstance(b, dict) and not b.get("disabled"):
                if b.get("mode") == "raw":
                    body = b.get("raw")
                elif b.get("mode") == "urlencoded" and isinstance(b.get("urlencoded"), list):
                    pairs = [f"{p.get('key')}={p.get('value', '') or ''}" for p in b["urlencoded"] if not p.get("disabled") and p.get("key") is not None]
                    body = "&".join(pairs)
            out.append(RequestDef(name_path=path, method=method, url=url_raw, headers=headers, body=body))

    walk(coll["item"])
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
