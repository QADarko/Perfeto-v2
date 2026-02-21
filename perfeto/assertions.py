# Assertions engine: parse x-perfeto-assert or structured checks; run status/header/jsonpath/body/max_ms.
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple

from perfeto.http import HttpResult
from perfeto.jsonpath import jsonpath_get

import dataclasses


@dataclasses.dataclass
class Assertion:
    type: str
    args: Dict[str, Any]


def parse_assertions(header_val: Optional[str]) -> List[Assertion]:
    if not header_val:
        return []
    parts = [p.strip() for p in header_val.split(";") if p.strip()]
    out: List[Assertion] = []
    for p in parts:
        if p.startswith("status="):
            try:
                out.append(Assertion("status", {"expected": int(p.split("=", 1)[1])}))
            except (ValueError, IndexError):
                pass
        elif p.startswith("max_ms="):
            try:
                out.append(Assertion("max_ms", {"expected": int(p.split("=", 1)[1])}))
            except (ValueError, IndexError):
                pass
        elif p.startswith("header:") and "~" in p:
            left, expected = p.split("~", 1)
            hname = left.split(":", 1)[1].strip().lower()
            out.append(Assertion("header_contains", {"name": hname, "expected": expected}))
        elif p.startswith("header_exists="):
            out.append(Assertion("header_exists", {"name": p.split("=", 1)[1].strip().lower()}))
        elif p.startswith("header_eq=") and ":" in p:
            name, expected = p.split("=", 1)[1].split(":", 1)
            out.append(Assertion("header_value", {"name": name.strip().lower(), "expected": expected.strip()}))
        elif p.startswith("body_contains="):
            out.append(Assertion("body_contains", {"substring": p.split("=", 1)[1]}))
        elif p.startswith("body_regex="):
            out.append(Assertion("body_regex", {"pattern": p.split("=", 1)[1]}))
        elif p.startswith("jsonpath_exists="):
            out.append(Assertion("jsonpath_exists", {"path": p.split("=", 1)[1].strip()}))
        elif p.startswith("jsonpath_eq=") and ":" in p:
            path, expected = p.split("=", 1)[1].split(":", 1)
            out.append(Assertion("jsonpath_eq", {"path": path.strip(), "expected": expected.strip()}))
        else:
            out.append(Assertion("unknown", {"raw": p}))
    return out


def checks_to_assertions(checks: List[Dict[str, Any]]) -> List[Assertion]:
    """Convert first-class check objects (e.g. from collection) to Assertion list."""
    out: List[Assertion] = []
    for c in checks or []:
        if not isinstance(c, dict):
            continue
        t = (c.get("type") or "").strip().lower()
        if t == "status":
            exp = c.get("expected")
            if exp is not None:
                out.append(Assertion("status", {"expected": int(exp)}))
        elif t == "max_ms":
            exp = c.get("max_ms")
            if exp is not None:
                out.append(Assertion("max_ms", {"expected": int(exp)}))
        elif t == "header_exists":
            name = c.get("name")
            if name:
                out.append(Assertion("header_exists", {"name": str(name).strip().lower()}))
        elif t == "header_value":
            name, exp = c.get("name"), c.get("value")
            if name is not None:
                out.append(Assertion("header_value", {"name": str(name).strip().lower(), "expected": str(exp or "")}))
        elif t == "header_contains":
            name, exp = c.get("name"), c.get("contains")
            if name is not None:
                out.append(Assertion("header_contains", {"name": str(name).strip().lower(), "expected": str(exp or "")}))
        elif t == "jsonpath_exists":
            path = c.get("path")
            if path:
                out.append(Assertion("jsonpath_exists", {"path": str(path).strip()}))
        elif t == "jsonpath_value":
            path, exp = c.get("path"), c.get("value")
            if path is not None:
                out.append(Assertion("jsonpath_eq", {"path": str(path).strip(), "expected": str(exp) if exp is not None else ""}))
        elif t == "body_contains":
            sub = c.get("substring") or c.get("contains")
            if sub is not None:
                out.append(Assertion("body_contains", {"substring": str(sub)}))
        elif t == "body_regex":
            pat = c.get("pattern") or c.get("regex")
            if pat:
                out.append(Assertion("body_regex", {"pattern": str(pat)}))
    return out


def run_assertions(result: HttpResult, assertions: List[Assertion]) -> Tuple[bool, List[Dict[str, Any]]]:
    details: List[Dict[str, Any]] = []
    passed_all = True
    parsed_json = None
    body_text = (result.body_text or "") if result.body_text else ""
    if any(a.type in ("jsonpath_exists", "jsonpath_eq") for a in assertions):
        try:
            parsed_json = json.loads(body_text) if body_text else None
        except Exception:
            parsed_json = None

    for a in assertions:
        ok = True
        msg = ""
        if a.type == "status":
            exp = a.args["expected"]
            ok = result.status == exp
            msg = f"status == {exp} (got {result.status})"
        elif a.type == "max_ms":
            exp = a.args["expected"]
            ok = result.elapsed_ms <= exp
            msg = f"elapsed_ms <= {exp} (got {result.elapsed_ms})"
        elif a.type == "header_contains":
            name = a.args["name"]
            exp = str(a.args["expected"])
            got = result.headers.get(name, "")
            ok = exp in got
            msg = f"header '{name}' contains '{exp}' (got '{got}')"
        elif a.type == "header_exists":
            name = a.args["name"]
            ok = name in result.headers
            msg = f"header '{name}' exists" if ok else f"header '{name}' missing"
        elif a.type == "header_value":
            name = a.args["name"]
            exp = str(a.args.get("expected", ""))
            got = result.headers.get(name, "")
            ok = got == exp
            msg = f"header '{name}' == '{exp}' (got '{got}')"
        elif a.type == "body_contains":
            sub = str(a.args.get("substring", ""))
            ok = sub in body_text
            msg = f"body contains '{sub[:50]}...'" if ok else f"body missing substring '{sub[:50]}...'"
        elif a.type == "body_regex":
            try:
                pat = a.args.get("pattern", "")
                ok = bool(re.search(pat, body_text or ""))
                msg = f"body matches regex" if ok else f"body did not match regex"
            except re.error:
                ok = False
                msg = "invalid regex"
        elif a.type == "jsonpath_exists":
            path = a.args["path"]
            if parsed_json is None:
                ok = False
                msg = f"json parse failed; cannot check exists({path})"
            else:
                exists, _ = jsonpath_get(parsed_json, path)
                ok = exists
                msg = f"jsonpath exists {path}"
        elif a.type == "jsonpath_eq":
            path = a.args["path"]
            exp = str(a.args.get("expected", ""))
            if parsed_json is None:
                ok = False
                msg = f"json parse failed; cannot check eq({path})"
            else:
                exists, val = jsonpath_get(parsed_json, path)
                ok = exists and (str(val) == exp)
                msg = f"jsonpath {path} == '{exp}' (got '{val}' exists={exists})"
        else:
            ok = False
            msg = f"unknown assertion: {a.args.get('raw')}"
        if not ok:
            passed_all = False
        details.append({"ok": ok, "type": a.type, "message": msg})
    return passed_all, details
