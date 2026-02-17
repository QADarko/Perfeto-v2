#!/usr/bin/env python3
"""
Perfeto v1.0 (MVP) - CLI-first
- Import Postman v2.1 collections
- Run functional API tests + assertions
- Basic load test (threaded) with safety cap
- Generate HTML report

Usage examples:
  python perfeto.py init
  python perfeto.py import-postman collection.json --env env.json
  python perfeto.py run --collection
  python perfeto.py run --request "Auth/Login"
  python perfeto.py load --collection --vus 5 --duration 30
  python perfeto.py report
"""

from __future__ import annotations

import argparse
import base64
import concurrent.futures as futures
import dataclasses
import datetime as dt
import json
import os
import re
import sys
import time
import traceback
import urllib.request
import urllib.error
from typing import Any, Dict, List, Optional, Tuple
from typing import NoReturn

PERFETO_DIR = ".perfeto"
COLLECTION_FILE = os.path.join(PERFETO_DIR, "collection.json")
ENV_FILE = os.path.join(PERFETO_DIR, "env.json")
LAST_RUN_FILE = os.path.join(PERFETO_DIR, "last_run.json")
LAST_REPORT_FILE = os.path.join(PERFETO_DIR, "last_report.html")
REPORTS_DIR = "reports"
WORKSPACES_DIR = os.path.join(PERFETO_DIR, "workspaces")


def get_workspace_paths(workspace_id: Optional[str] = None, environment: Optional[str] = None) -> Tuple[str, str, str]:
    """Return (collection_file, env_file, reports_dir). environment: e.g. PROD -> env_PROD.json, None -> env.json."""
    if not workspace_id or workspace_id == "default":
        if environment:
            return (COLLECTION_FILE, os.path.join(PERFETO_DIR, f"env_{environment}.json"), REPORTS_DIR)
        return (COLLECTION_FILE, ENV_FILE, REPORTS_DIR)
    base = os.path.join(WORKSPACES_DIR, workspace_id)
    env_name = f"env_{environment}.json" if environment else "env.json"
    return (
        os.path.join(base, "collection.json"),
        os.path.join(base, env_name),
        os.path.join(base, "reports"),
    )

LAST_API_FILE = os.path.join(PERFETO_DIR, "last_api.json")
LAST_LOAD_FILE = os.path.join(PERFETO_DIR, "last_load.json")
LAST_SECURITY_FILE = os.path.join(PERFETO_DIR, "last_security.json")
LAST_SUITE_FILE = os.path.join(PERFETO_DIR, "last_suite.json")

LAST_API_REPORT = os.path.join(PERFETO_DIR, "last_api_report.html")
LAST_LOAD_REPORT = os.path.join(PERFETO_DIR, "last_load_report.html")
LAST_SECURITY_REPORT = os.path.join(PERFETO_DIR, "last_security_report.html")
LAST_SUITE_REPORT = os.path.join(PERFETO_DIR, "last_suite_report.html")


DEFAULT_TIMEOUT_S = 30
MAX_VUS_CAP = 20  # safety cap for v1.0


# -----------------------------
# Utilities
# -----------------------------
_VAR_RE = re.compile(r"\{\{([A-Za-z0-9_.-]+)\}\}")

def render_template(s: Optional[str], env: Dict[str, Any]) -> Optional[str]:
    if s is None:
        return None

    def repl(m: re.Match) -> str:
        key = m.group(1)
        val = env.get(key)
        return "" if val is None else str(val)

    return _VAR_RE.sub(repl, s)

def die(msg: str, code: int = 2) -> NoReturn:
    print(f"[perfeto] {msg}", file=sys.stderr)
    raise SystemExit(code)


def ensure_project() -> None:
    if not os.path.isdir(PERFETO_DIR):
        die("Not a Perfeto project. Run: python perfeto.py init")


def read_json(path: str) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)
 

def read_file_b64(path: str) -> Optional[str]:
    try:
        with open(path, "rb") as f:
            return base64.b64encode(f.read()).decode("ascii")
    except Exception:
        return None

def write_json(path: str, data: Any) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()

def ts_for_filename() -> str: # pyright: ignore[reportRedeclaration]
    return dt.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")


def save_run_and_report(
    run_data: Dict[str, Any],
    prefix: str,
    workspace_id: Optional[str] = None,
    reports_dir_abs: Optional[str] = None,
) -> Tuple[str, str]:  # pyright: ignore[reportRedeclaration]
    """Save run JSON and HTML report. Use reports_dir_abs when called from backend so save/load use same path."""
    if reports_dir_abs is not None:
        reports_dir = reports_dir_abs
    else:
        _coll, _env, reports_dir = get_workspace_paths(workspace_id)
    os.makedirs(reports_dir, exist_ok=True)
    stamp = ts_for_filename()
    # sanitize prefix to produce a safe filename on all platforms
    def _sanitize(s: str) -> str:
        invalid = '<>:"/\\|?*'
        for ch in invalid:
            s = s.replace(ch, '_')
        s = re.sub(r'[\x00-\x1f]', '_', s)
        return s.rstrip(' .')
    base = f"{_sanitize(prefix)}_{stamp}"
    json_path = os.path.join(reports_dir, base + ".json")
    html_path = os.path.join(reports_dir, base + ".html")

    write_json(json_path, run_data)
    html = generate_report(run_data)
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html)

    return json_path, html_path



VAR_PATTERN = re.compile(r"{{\s*([A-Za-z0-9_.-]+)\s*}}")


def resolve_vars(text: str, env: Dict[str, Any]) -> str:
    if not isinstance(text, str):
        return text

    def repl(m: re.Match) -> str:
        key = m.group(1)
        val = env.get(key)
        return str(val) if val is not None else m.group(0)

    return VAR_PATTERN.sub(repl, text)


def flatten_env(env: Dict[str, Any]) -> Dict[str, Any]:
    """
    Accepts either:
      - {"base_url": "...", "token": "..."}
      - Postman environment-like: {"values": [{"key":"base_url","value":"..."}]}
    """
    if "values" in env and isinstance(env["values"], list):
        out: Dict[str, Any] = {}
        for item in env["values"]:
            if isinstance(item, dict) and "key" in item:
                out[item["key"]] = item.get("value")
        return out
    return env


# -----------------------------
# Minimal JSONPath (v1.0)
# Supports: $.a.b[0].c  and existence / equals checks
# -----------------------------

JSONPATH_TOKEN = re.compile(r"""
    (?:
      \.([A-Za-z0-9_-]+)      # .key
    )
    |
    (?:
      \[([0-9]+)\]            # [index]
    )
""", re.VERBOSE)


def jsonpath_get(obj: Any, path: str) -> Tuple[bool, Any]:
    """
    Returns (exists, value).
    Supported paths:
      - $.a.b
      - $.a.b[0].c
    """
    if not isinstance(path, str) or not path.startswith("$."):
        return False, None

    cur = obj
    for m in JSONPATH_TOKEN.finditer(path[1:]):  # skip initial '$'
        key = m.group(1)
        idx = m.group(2)
        if key is not None:
            if isinstance(cur, dict) and key in cur:
                cur = cur[key]
            else:
                return False, None
        elif idx is not None:
            if isinstance(cur, list):
                i = int(idx)
                if 0 <= i < len(cur):
                    cur = cur[i]
                else:
                    return False, None
            else:
                return False, None
    return True, cur


# -----------------------------
# Postman parsing
# -----------------------------

@dataclasses.dataclass
class RequestDef:
    name_path: str  # "Folder/Subfolder/RequestName"
    method: str
    url: str
    headers: Dict[str, str]
    body: Optional[str]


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

            # Folder
            if "item" in it and isinstance(it["item"], list):
                walk(it["item"], path)
                continue

            # Request
            req = it.get("request")
            if not isinstance(req, dict):
                continue

            method = str(req.get("method", "GET")).upper()

            # URL: may be object with raw
            url_val = req.get("url")
            url_raw = None
            if isinstance(url_val, str):
                url_raw = url_val
            elif isinstance(url_val, dict):
                url_raw = url_val.get("raw")
                if not url_raw:
                    # Construct from host/path if raw missing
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
            hdrs = req.get("header", [])
            if isinstance(hdrs, list):
                for h in hdrs:
                    if isinstance(h, dict) and h.get("key") and not h.get("disabled"):
                        headers[str(h["key"])] = str(h.get("value", ""))

            body = None
            b = req.get("body")
            if isinstance(b, dict) and not b.get("disabled"):
                mode = b.get("mode")
                if mode == "raw":
                    body = b.get("raw")
                elif mode == "urlencoded" and isinstance(b.get("urlencoded"), list):
                    # basic urlencoding for v1.0
                    pairs = []
                    for p in b["urlencoded"]:
                        if p.get("disabled"):
                            continue
                        k = p.get("key")
                        v = p.get("value")
                        if k is not None:
                            pairs.append(f"{k}={v if v is not None else ''}")
                    body = "&".join(pairs)

            out.append(RequestDef(name_path=path, method=method, url=url_raw, headers=headers, body=body))

    walk(coll["item"])
    return out


# -----------------------------
# HTTP execution (stdlib)
# -----------------------------

@dataclasses.dataclass
class HttpResult:
    ok: bool
    status: Optional[int]
    elapsed_ms: int
    headers: Dict[str, str]
    body_text: str
    error: Optional[str]


def http_request(method: str, url: str, headers: Dict[str, str], body: Optional[str], timeout_s: int) -> HttpResult:
    start = time.perf_counter()
    req_body = None
    if body is not None:
        req_body = body.encode("utf-8")

    # urllib requires bytes and method available in Python3.7+
    req = urllib.request.Request(url=url, data=req_body, headers=headers, method=method)

    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            raw = resp.read()
            elapsed_ms = int((time.perf_counter() - start) * 1000)
            resp_headers = {}
            for k, v in resp.headers.items():
                if k is None:
                    continue
                resp_headers[str(k).lower()] = str(v)
            text = raw.decode("utf-8", errors="replace")
            return HttpResult(ok=True, status=resp.status, elapsed_ms=elapsed_ms, headers=resp_headers, body_text=text, error=None)
    except urllib.error.HTTPError as e:
        # HTTPError is also a response
        try:
            raw = e.read()
            text = raw.decode("utf-8", errors="replace")
        except Exception:
            text = ""
        elapsed_ms = int((time.perf_counter() - start) * 1000)
        resp_headers = {}
        if e.headers:
            for k, v in e.headers.items():
                if k is None:
                    continue
                resp_headers[str(k).lower()] = str(v)
        return HttpResult(ok=False, status=getattr(e, "code", None), elapsed_ms=elapsed_ms, headers=resp_headers, body_text=text, error=f"HTTPError: {e}")
    except Exception as e:
        elapsed_ms = int((time.perf_counter() - start) * 1000)
        return HttpResult(ok=False, status=None, elapsed_ms=elapsed_ms, headers={}, body_text="", error=f"{type(e).__name__}: {e}")


# -----------------------------
# Assertions
# -----------------------------

@dataclasses.dataclass
class Assertion:
    type: str
    args: Dict[str, Any]

SEC_HEADERS = [
    "strict-transport-security",
    "content-security-policy",
    "x-frame-options",
    "x-content-type-options",
    "referrer-policy",
    "permissions-policy"
]

def security_scan_from_results(functional_run: Dict[str, Any]) -> Dict[str, Any]: # pyright: ignore[reportRedeclaration]
    """
    Builds a security report from a functional run.
    Non-invasive: only inspects URL scheme + response headers.
    """
    started = now_iso()
    items = functional_run.get("results", [])
    findings = []

    for r in items:
        url = r.get("url") or ""
        headers = r.get("response_headers") or {}
        # headers are already lowercased in our HttpResult; we store them below in cmd_run patch
        missing = [h for h in SEC_HEADERS if h not in headers]

        entry = {
            "name_path": r.get("name_path"),
            "url": url,
            "https": url.lower().startswith("https://"),
            "missing_headers": missing,
            "present_headers": {h: headers.get(h) for h in SEC_HEADERS if h in headers},
        }
        findings.append(entry)

    # scoring (simple)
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
        "findings": findings
    }

def parse_assertions(header_val: Optional[str]) -> List[Assertion]:
    """
    Assertions can be declared via header: x-perfeto-assert
    Format (semicolon separated):
      status=200
      max_ms=800
      header:content-type~application/json
      jsonpath_exists=$.data.token
      jsonpath_eq=$.data.user.id:123

    Example:
      x-perfeto-assert: status=200; max_ms=1000; jsonpath_exists=$.data.token
    """
    if not header_val:
        return []
    parts = [p.strip() for p in header_val.split(";") if p.strip()]
    out: List[Assertion] = []
    for p in parts:
        if p.startswith("status="):
            out.append(Assertion("status", {"expected": int(p.split("=", 1)[1])}))
        elif p.startswith("max_ms="):
            out.append(Assertion("max_ms", {"expected": int(p.split("=", 1)[1])}))
        elif p.startswith("header:") and "~" in p:
            # header:<name>~<expected_substring>
            left, expected = p.split("~", 1)
            hname = left.split(":", 1)[1].strip().lower()
            out.append(Assertion("header_contains", {"name": hname, "expected": expected}))
        elif p.startswith("jsonpath_exists="):
            out.append(Assertion("jsonpath_exists", {"path": p.split("=", 1)[1].strip()}))
        elif p.startswith("jsonpath_eq=") and ":" in p:
            # jsonpath_eq=$.a.b:VALUE
            path, expected = p.split("=", 1)[1].split(":", 1)
            out.append(Assertion("jsonpath_eq", {"path": path.strip(), "expected": expected.strip()}))
        else:
            out.append(Assertion("unknown", {"raw": p}))
    return out


def run_assertions(result: HttpResult, assertions: List[Assertion]) -> Tuple[bool, List[Dict[str, Any]]]:
    details: List[Dict[str, Any]] = []
    passed_all = True

    # parse JSON once if needed
    parsed_json = None
    needs_json = any(a.type in ("jsonpath_exists", "jsonpath_eq") for a in assertions)
    if needs_json:
        try:
            parsed_json = json.loads(result.body_text) if result.body_text else None
        except Exception:
            parsed_json = None

    for a in assertions:
        ok = True
        msg = ""
        if a.type == "status":
            exp = a.args["expected"]
            ok = (result.status == exp)
            msg = f"status == {exp} (got {result.status})"
        elif a.type == "max_ms":
            exp = a.args["expected"]
            ok = (result.elapsed_ms <= exp)
            msg = f"elapsed_ms <= {exp} (got {result.elapsed_ms})"
        elif a.type == "header_contains":
            name = a.args["name"]
            exp = str(a.args["expected"])
            got = result.headers.get(name, "")
            ok = exp in got
            msg = f"header '{name}' contains '{exp}' (got '{got}')"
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
            exp = str(a.args["expected"])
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


# -----------------------------
# Runner
# -----------------------------

def load_project_collection_env(workspace_id: Optional[str] = None, environment: Optional[str] = None) -> Tuple[List[RequestDef], Dict[str, Any]]:
    ensure_project()
    coll_file, env_file, _ = get_workspace_paths(workspace_id, environment)
    if not os.path.isfile(coll_file):
        die("No collection imported. Run: python perfeto.py import-postman <collection.json> --env <env.json>")
    coll = read_json(coll_file)
    if not os.path.isfile(env_file) and environment:
        _, env_file, _ = get_workspace_paths(workspace_id, None)
    env = flatten_env(read_json(env_file)) if os.path.isfile(env_file) else {}
    reqs = [RequestDef(**r) for r in coll["requests"]]
    return reqs, env


def prepare_request(req: RequestDef, env: Dict[str, Any]) -> RequestDef:
    url = resolve_vars(req.url, env)
    headers = {k: resolve_vars(v, env) for k, v in req.headers.items()}
    body = resolve_vars(req.body, env) if req.body is not None else None

    # If auth is in env as basic_user/basic_pass and no Authorization header -> add
    if "authorization" not in {k.lower() for k in headers.keys()}:
        u = env.get("basic_user")
        p = env.get("basic_pass")
        if u is not None and p is not None:
            token = base64.b64encode(f"{u}:{p}".encode("utf-8")).decode("ascii")
            headers["Authorization"] = f"Basic {token}"

    return RequestDef(name_path=req.name_path, method=req.method, url=url, headers=headers, body=body)


def select_requests(
    all_reqs: List[RequestDef],
    name_path: Optional[str],
    is_collection: bool,
    index: Optional[int] = None
) -> List[RequestDef]:
    if index is not None:
        if index < 0 or index >= len(all_reqs):
            die(f"Index out of range. Valid range: 0–{len(all_reqs)-1}")
        return [all_reqs[index]]
    if is_collection:
        return all_reqs
    if not name_path:
        die("Provide either --collection or --request <name_path>")
    for r in all_reqs:
        if r.name_path == name_path:
            return [r]
    # simple contains match fallback
    matches = [r for r in all_reqs if name_path.lower() in r.name_path.lower()]
    if len(matches) == 1:
        return matches
    if not matches:
        die(f"Request not found: {name_path}")
    die(f"Multiple requests match '{name_path}'. Use the full name_path. Matches:\n  - " + "\n  - ".join(m.name_path for m in matches))


def run_functional(reqs: List[RequestDef], env: Dict[str, Any], timeout_s: int) -> Dict[str, Any]:
    results: List[Dict[str, Any]] = []
    started = now_iso()

    for r in reqs:
        pr = prepare_request(r, env)
        # assertions declared via header:
        assert_header = None
        for k, v in pr.headers.items():
            if k.lower() == "x-perfeto-assert":
                assert_header = v
                break
        assertions = parse_assertions(assert_header)

        res = http_request(pr.method, pr.url, pr.headers, pr.body, timeout_s)
        passed, assert_details = run_assertions(res, assertions)

        results.append({
            "name_path": pr.name_path,
            "method": pr.method,
            "url": pr.url,
            "elapsed_ms": res.elapsed_ms,
            "status": res.status,
            "ok": bool(res.ok and passed),
            "error": res.error,
            "assertions": assert_details,
            "response_headers": res.headers,
        })

    finished = now_iso()
    latencies = [r["elapsed_ms"] for r in results if isinstance(r.get("elapsed_ms"), (int, float))]
    return {
        "type": "functional",
        "started_at": started,
        "finished_at": finished,
        "count": len(results),
        "passed": sum(1 for x in results if x["ok"]),
        "failed": sum(1 for x in results if not x["ok"]),
        "results": results,
        "avg_ms": int(sum(latencies) / len(latencies)) if latencies else None,
        "p95_ms": percentile([int(x) for x in latencies], 0.95) if latencies else None,
        "p99_ms": percentile([int(x) for x in latencies], 0.99) if latencies else None,
    }


def load_worker(req: RequestDef, env: Dict[str, Any], timeout_s: int) -> Dict[str, Any]:
    pr = prepare_request(req, env)
    res = http_request(pr.method, pr.url, pr.headers, pr.body, timeout_s)
    return {
        "name_path": pr.name_path,
        "elapsed_ms": res.elapsed_ms,
        "status": res.status,
        "ok": bool(res.ok),
        "error": res.error,
        "ts": time.time(),
    }


def percentile(values: List[int], p: float) -> Optional[int]:
    if not values:
        return None
    vals = sorted(values)
    k = int(round((len(vals) - 1) * p))
    return vals[min(max(k, 0), len(vals) - 1)]


def run_load(reqs: List[RequestDef], env: Dict[str, Any], timeout_s: int, vus: int, duration_s: int) -> Dict[str, Any]:
    if vus > MAX_VUS_CAP:
        die(f"Refusing to run: vus={vus} exceeds MAX_VUS_CAP={MAX_VUS_CAP} (safety).")

    started_at = now_iso()
    t_end = time.time() + duration_s

    # simple strategy: each worker loops requests round-robin
    req_list = list(reqs)
    if not req_list:
        die("No requests to load test.")

    all_samples: List[Dict[str, Any]] = []
    lock = None  # avoid threading.Lock to keep imports minimal; we merge futures results

    def vu_loop(vu_id: int) -> List[Dict[str, Any]]:
        samples: List[Dict[str, Any]] = []
        i = 0
        while time.time() < t_end:
            req = req_list[i % len(req_list)]
            s = load_worker(req, env, timeout_s)
            s["vu"] = vu_id
            samples.append(s)
            i += 1
        return samples

    with futures.ThreadPoolExecutor(max_workers=vus) as ex:
        futs = [ex.submit(vu_loop, i + 1) for i in range(vus)]
        for f in futures.as_completed(futs):
            all_samples.extend(f.result())

    latencies = [s["elapsed_ms"] for s in all_samples if isinstance(s.get("elapsed_ms"), int)]
    ok_count = sum(1 for s in all_samples if s.get("ok"))
    fail_count = len(all_samples) - ok_count

    n_samples = len(all_samples)
    summary = {
        "type": "load",
        "started_at": started_at,
        "finished_at": now_iso(),
        "vus": vus,
        "duration_s": duration_s,
        "samples": n_samples,
        "ok": ok_count,
        "failed": fail_count,
        "avg_ms": int(sum(latencies) / len(latencies)) if latencies else None,
        "p50_ms": percentile(latencies, 0.50),
        "p95_ms": percentile(latencies, 0.95),
        "p99_ms": percentile(latencies, 0.99),
        "rps": round(n_samples / duration_s, 2) if duration_s else None,
        "error_rate_pct": round(100.0 * fail_count / n_samples, 2) if n_samples else None,
        "by_request": {},
        "results": all_samples[:2000],  # cap stored samples to keep file small
        "truncated": len(all_samples) > 2000,
    }

    # Aggregate per request
    per: Dict[str, List[int]] = {}
    per_fail: Dict[str, int] = {}
    for s in all_samples:
        key = s["name_path"]
        per.setdefault(key, []).append(s.get("elapsed_ms", 0))
        if not s.get("ok"):
            per_fail[key] = per_fail.get(key, 0) + 1
    by_req: Dict[str, Any] = {}
    for k, vals in per.items():
        vals2 = [v for v in vals if isinstance(v, int)]
        by_req[k] = {
            "samples": len(vals2),
            "avg_ms": int(sum(vals2) / len(vals2)) if vals2 else None,
            "p50_ms": percentile(vals2, 0.50),
            "p95_ms": percentile(vals2, 0.95),
            "failed": per_fail.get(k, 0),
        }
    summary["by_request"] = by_req
    return summary


# -----------------------------
# Reporting
# -----------------------------

def html_escape(s: str) -> str:
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")

def svg_pie(passed: int, failed: int, size: int = 160) -> str:
    total = max(passed + failed, 1)
    passed_pct = int(round(100.0 * passed / total))

    r = size // 2 - 6
    cx = cy = size // 2

    import math

    def polar(a_deg: float) -> Tuple[float, float]:
        a = math.radians(a_deg - 90)
        return (cx + r * math.cos(a), cy + r * math.sin(a))

    def center_label(pct: int, p: int, t: int) -> str:
        # Use dark text; it looks fine in both themes because the pie sits on a light-ish box.
        return f"""
          <text x="{cx}" y="{cy-2}" text-anchor="middle" font-size="18" font-weight="800" fill="#111">{pct}%</text>
          <text x="{cx}" y="{cy+16}" text-anchor="middle" font-size="11" font-weight="700" fill="#555">pass · {p}/{t}</text>
        """

    if passed == 0:
        return f"""
        <svg width="{size}" height="{size}" viewBox="0 0 {size} {size}">
          <circle cx="{cx}" cy="{cy}" r="{r}" fill="#f87171"/>
          <circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#ddd"/>
          {center_label(0, 0, total)}
        </svg>
        """

    if failed == 0:
        return f"""
        <svg width="{size}" height="{size}" viewBox="0 0 {size} {size}">
          <circle cx="{cx}" cy="{cy}" r="{r}" fill="#34d399"/>
          <circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#ddd"/>
          {center_label(100, passed, total)}
        </svg>
        """

    passed_angle = 360.0 * (passed / total)
    x1, y1 = polar(0)
    x2, y2 = polar(passed_angle)
    large = 1 if passed_angle > 180 else 0

    return f"""
    <svg width="{size}" height="{size}" viewBox="0 0 {size} {size}">
      <circle cx="{cx}" cy="{cy}" r="{r}" fill="#f87171"/>
      <path d="M {cx} {cy} L {x1:.2f} {y1:.2f} A {r} {r} 0 {large} 1 {x2:.2f} {y2:.2f} Z" fill="#34d399"/>
      <circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#ddd"/>
      {center_label(passed_pct, passed, total)}
    </svg>
    """



def svg_bar(labels: List[str], values: List[int], width: int = 820, height: int = 240) -> str:
    n = max(len(values), 1)
    maxv = max(values) if values else 1
    maxv = max(maxv, 1)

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
            lab = labels[i][:18]
            ticks.append(f'<text x="{x:.1f}" y="{height-10}" font-size="10" fill="#555">{html_escape(lab)}</text>')

    return f"""<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}">
      <rect x="0" y="0" width="{width}" height="{height}" fill="white"/>
      {''.join(bars)}
      {''.join(ticks)}
    </svg>"""
def render_api_results_table(api: Dict[str, Any]) -> str:
    rows = ""
    for r in api.get("results", []):
        rows += (
            "<tr>"
            f"<td>{html_escape(r.get('name_path',''))}</td>"
            f"<td>{html_escape(r.get('method',''))}</td>"
            f"<td>{html_escape(str(r.get('status')))}</td>"
            f"<td>{html_escape(str(r.get('elapsed_ms')))}</td>"
            f"<td>{'✅' if r.get('ok') else '❌'}</td>"
            f"<td>{html_escape(r.get('error') or '')}</td>"
            "</tr>"
        )
    head = "<tr><th>Request</th><th>Method</th><th>Status</th><th>ms</th><th>OK</th><th>Error</th></tr>"
    return f"<table>{head}{rows}</table>"

def render_load_by_request_table(load: Dict[str, Any]) -> str:
    rows = ""
    by = load.get("by_request", {}) or {}
    for name, info in by.items():
        rows += (
            "<tr>"
            f"<td>{html_escape(name)}</td>"
            f"<td>{html_escape(str(info.get('samples')))}</td>"
            f"<td>{html_escape(str(info.get('avg_ms')))}</td>"
            f"<td>{html_escape(str(info.get('p95_ms')))}</td>"
            f"<td>{html_escape(str(info.get('failed')))}</td>"
            "</tr>"
        )
    head = "<tr><th>Request</th><th>Samples</th><th>Avg ms</th><th>P95 ms</th><th>Failed</th></tr>"
    return f"<table>{head}{rows}</table>"

def render_security_findings_table(sec: Dict[str, Any]) -> str:
    rows = ""
    for f in sec.get("findings", []) or []:
        missing = f.get("missing_headers", []) or []
        rows += (
            "<tr>"
            f"<td>{html_escape(f.get('name_path',''))}</td>"
            f"<td>{'✅' if f.get('https_ok') else '❌'}</td>"
            f"<td>{html_escape(', '.join(missing) if missing else '—')}</td>"
            "</tr>"
        )
    head = "<tr><th>Request</th><th>HTTPS</th><th>Missing Security Headers</th></tr>"
    return f"<table>{head}{rows}</table>"

def generate_report(data: Dict[str, Any]) -> str:
    run_type = data.get("type", "run")
    title = f"Perfeto Report — {run_type.upper()}"
    meta = f"{html_escape(data.get('started_at',''))} → {html_escape(data.get('finished_at',''))}"

    # -----------------------------
    # Charts (offline SVG)
    # -----------------------------
    pie_html = ""
    bar_html = ""

    details_html = ""

    if run_type == "functional":
        details_html = f"""
        <h2>Details</h2>
        {render_api_results_table(data)}
    """

    elif run_type == "load":
        details_html = f"""
      <h2>Details</h2>
      {render_load_by_request_table(data)}
    """

    elif run_type == "security":
        details_html = f"""
        <h2>Details</h2>
        {render_security_findings_table(data)}
    """

    elif run_type == "suite":
        api = data.get("api", {}) or {}
        load = data.get("load", {}) or {}
        sec = data.get("security", {}) or {}

        details_html = f"""
      <h2>API</h2>
      {render_api_results_table(api)}

      <h2>Load</h2>
      {render_load_by_request_table(load)}

      <h2>Security</h2>
      {render_security_findings_table(sec)}
    """
    # -----------------------------
    # Build summary + table (type-specific)
    # -----------------------------
    summary_block = ""
    table_head = ""
    rows = ""

    if run_type == "functional":
        summary_block = f"""
        <div class="cards">
          <div class="card"><div class="k">Total</div><div class="v">{data.get('count')}</div></div>
          <div class="card"><div class="k">Passed</div><div class="v">{data.get('passed')}</div></div>
          <div class="card"><div class="k">Failed</div><div class="v">{data.get('failed')}</div></div>
        </div>
        """
        table_head = "<tr><th>Request</th><th>Method</th><th>Status</th><th>ms</th><th>OK</th><th>Error</th></tr>"

        for r in data.get("results", []):
            status = r.get("status")
            ok = r.get("ok")
            rows += (
                "<tr>"
                f"<td>{html_escape(r.get('name_path',''))}</td>"
                f"<td>{html_escape(r.get('method',''))}</td>"
                f"<td>{html_escape(str(status))}</td>"
                f"<td>{html_escape(str(r.get('elapsed_ms')))}</td>"
                f"<td>{'✅' if ok else '❌'}</td>"
                f"<td>{html_escape(r.get('error') or '')}</td>"
                "</tr>"
            )

    elif run_type == "load":
        duration_s = int(data.get("duration_s") or 0)
        samples = int(data.get("samples") or 0)
        rps = round(samples / duration_s, 2) if duration_s > 0 else 0

        summary_block = f"""
        <div class="cards">
          <div class="card"><div class="k">VUs</div><div class="v">{data.get('vus')}</div></div>
          <div class="card"><div class="k">Duration</div><div class="v">{data.get('duration_s')}s</div></div>
          <div class="card"><div class="k">Samples</div><div class="v">{samples}</div></div>
          <div class="card"><div class="k">RPS</div><div class="v">{rps}</div></div>
          <div class="card"><div class="k">P95</div><div class="v">{data.get('p95_ms')} ms</div></div>
          <div class="card"><div class="k">Failed</div><div class="v">{data.get('failed')}</div></div>
        </div>
        """
        table_head = "<tr><th>Request</th><th>Samples</th><th>Avg ms</th><th>P95 ms</th><th>Failed</th></tr>"

        by = data.get("by_request", {}) or {}
        for name, info in by.items():
            rows += (
                "<tr>"
                f"<td>{html_escape(name)}</td>"
                f"<td>{html_escape(str(info.get('samples')))}</td>"
                f"<td>{html_escape(str(info.get('avg_ms')))}</td>"
                f"<td>{html_escape(str(info.get('p95_ms')))}</td>"
                f"<td>{html_escape(str(info.get('failed')))}</td>"
                "</tr>"
            )

    elif run_type == "security":
        count = int(data.get("count") or 0)
        https_ok = int(data.get("https_ok") or 0)
        weak = int(data.get("weak_or_missing") or 0)

        summary_block = f"""
        <div class="cards">
          <div class="card"><div class="k">Endpoints</div><div class="v">{count}</div></div>
          <div class="card"><div class="k">HTTPS OK</div><div class="v">{https_ok}</div></div>
          <div class="card"><div class="k">Needs Attention</div><div class="v">{weak}</div></div>
          <div class="card"><div class="k">Headers Checked</div><div class="v">6</div></div>
        </div>
        """
        table_head = "<tr><th>Request</th><th>HTTPS</th><th>Missing Headers</th></tr>"

        for f in data.get("findings", []):
            missing = f.get("missing_headers", []) or []
            rows += (
                "<tr>"
                f"<td>{html_escape(f.get('name_path',''))}</td>"
                f"<td>{'✅' if f.get('https') else '❌'}</td>"
                f"<td>{html_escape(', '.join(missing))}</td>"
                "</tr>"
            )

    elif run_type == "suite":
        api = data.get("api", {}) or {}
        load = data.get("load", {}) or {}
        sec = data.get("security", {}) or {}

        duration_s = int(load.get("duration_s") or 0)
        samples = int(load.get("samples") or 0)
        rps = round(samples / duration_s, 2) if duration_s > 0 else 0

        summary_block = f"""
        <div class="cards">
          <div class="card"><div class="k">API Passed</div><div class="v">{api.get('passed')}</div></div>
          <div class="card"><div class="k">API Failed</div><div class="v">{api.get('failed')}</div></div>
          <div class="card"><div class="k">Load Samples</div><div class="v">{samples}</div></div>
          <div class="card"><div class="k">Load RPS</div><div class="v">{rps}</div></div>
          <div class="card"><div class="k">Load P95</div><div class="v">{load.get('p95_ms')} ms</div></div>
          <div class="card"><div class="k">HTTPS OK</div><div class="v">{sec.get('https_ok')}</div></div>
        </div>
        """

        table_head = "<tr><th>Request</th><th>Samples</th><th>Avg ms</th><th>P95 ms</th><th>Failed</th></tr>"
        by = (load.get("by_request") or {})
        for name, info in by.items():
            rows += (
                "<tr>"
                f"<td>{html_escape(name)}</td>"
                f"<td>{html_escape(str(info.get('samples')))}</td>"
                f"<td>{html_escape(str(info.get('avg_ms')))}</td>"
                f"<td>{html_escape(str(info.get('p95_ms')))}</td>"
                f"<td>{html_escape(str(info.get('failed')))}</td>"
                "</tr>"
            )

    else:
        summary_block = f"""
        <div class="cards">
          <div class="card"><div class="k">Type</div><div class="v">{html_escape(str(run_type))}</div></div>
        </div>
        """
        table_head = "<tr><th>Info</th></tr>"
        rows = "<tr><td>No renderer for this report type yet.</td></tr>"

    # -----------------------------
    # Logo + favicon (optional)
    # -----------------------------
    logo_b64 = read_file_b64(os.path.join("assets", "logo.png"))
    if logo_b64:
        logo_html = f'<img class="logo" src="data:image/png;base64,{logo_b64}" alt="Perfeto logo" />'
    else:
        logo_html = '<div class="logo-fallback">Perfeto</div>'

    icon_b64 = read_file_b64(os.path.join("assets", "icon.png"))
    favicon_tag = ""
    if icon_b64:
        favicon_tag = f'<link rel="icon" type="image/png" href="data:image/png;base64,{icon_b64}">'

    # -----------------------------
    # Determine overall status badge
    # -----------------------------
    status_text = "OK"
    status_class = "ok"

    if run_type == "functional":
        status_text = "PASSED" if int(data.get("failed", 0)) == 0 else "FAILED"
        status_class = "ok" if status_text == "PASSED" else "bad"

    elif run_type == "load":
        status_text = "PASSED" if int(data.get("failed", 0)) == 0 else "FAILED"
        status_class = "ok" if status_text == "PASSED" else "bad"

    elif run_type == "security":
        status_text = "OK" if int(data.get("https_ok", 0)) > 0 else "CHECK"
        status_class = "ok" if status_text == "OK" else "warn"

    elif run_type == "suite":
        api = data.get("api", {}) or {}
        load = data.get("load", {}) or {}
        failed = int(api.get("failed", 0)) + int(load.get("failed", 0))
        status_text = "PASSED" if failed == 0 else "FAILED"
        status_class = "ok" if status_text == "PASSED" else "bad"

    run_badge = (run_type or "run").upper()

    # -----------------------------
    # Return HTML (keep your v1.0.1 template)
    # -----------------------------
    return f"""<!doctype html>
<html data-theme="dark">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{html_escape(title)}</title>
  {favicon_tag}
  <style>
    :root {{
      --bg: #0b1220;
      --panel: #111827;
      --panel2: #1f2937;
      --text: #e6e9ef;
      --muted: #a8b0c0;
      --border: #1F2937;
      --shadow: 0 10px 30px rgba(0,0,0,0.35);

      --ok: #34d399;
      --bad: #f87171;
      --warn: #fbbf24;

      --accent: #1E4FD6;
      --accent2: #2563eb;
      --tableRow: rgba(255,255,255,0.03);
    }}

    [data-theme="light"] {{
      --bg: #f7f8fb;
      --panel: #ffffff;
      --panel2: #f9fafb;
      --text: #101828;
      --muted: #667085;
      --border: #e5e7eb;
      --shadow: 0 12px 28px rgba(16,24,40,0.10);

      --ok: #059669;
      --bad: #dc2626;
      --warn: #d97706;

      --accent: #1E4FD6;
      --accent2: #2563eb;
      --tableRow: rgba(16,24,40,0.03);
    }}

    body {{
      margin: 0;
      font-family: ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, Arial, "Noto Sans", "Apple Color Emoji", "Segoe UI Emoji";
      background: var(--bg);
      color: var(--text);
    }}

    .container {{
      max-width: 1100px;
      margin: 0 auto;
      padding: 22px 18px 46px;
    }}

    .header {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 16px 16px;
      box-shadow: var(--shadow);
    }}

    .brand {{
      display: flex;
      align-items: center;
      gap: 12px;
      min-width: 0;
    }}

    .logo {{
      height: 54px;
      width: auto;
      display: block;
      border-radius: 12px;
      background: rgba(255,255,255,0.06);
      padding: 6px;
      border: 1px solid var(--border);
    }}

    .logo-fallback {{
      height: 54px;
      display: grid;
      place-items: center;
      padding: 0 14px;
      border-radius: 12px;
      border: 1px solid var(--border);
      background: rgba(255,255,255,0.06);
      font-weight: 800;
      letter-spacing: 0.3px;
    }}

    .brand-text {{
      min-width: 0;
    }}

    .title {{
      margin: 0;
      font-size: 18px;
      font-weight: 800;
      line-height: 1.2;
      letter-spacing: 0.2px;
    }}

    .subtitle {{
      margin-top: 4px;
      font-size: 12px;
      color: var(--muted);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }}

    .badges {{
      display: flex;
      align-items: center;
      gap: 10px;
      flex-wrap: wrap;
      justify-content: flex-end;
    }}

    .badge {{
      font-size: 12px;
      padding: 7px 10px;
      border-radius: 999px;
      border: 1px solid var(--border);
      background: rgba(255,255,255,0.04);
      color: var(--text);
      font-weight: 700;
    }}

    .badge.ok {{ border-color: rgba(52,211,153,0.35); color: var(--ok); }}
    .badge.bad {{ border-color: rgba(248,113,113,0.35); color: var(--bad); }}
    .badge.warn {{ border-color: rgba(251,191,36,0.35); color: var(--warn); }}

    .toggle {{
      cursor: pointer;
      border: 1px solid var(--border);
      background: rgba(255,255,255,0.05);
      color: var(--text);
      border-radius: 12px;
      padding: 9px 12px;
      font-weight: 800;
    }}

    .cards {{
      margin-top: 14px;
      display: grid;
      grid-template-columns: repeat(12, 1fr);
      gap: 12px;
    }}

    .card {{
      grid-column: span 3;
      border: 1px solid var(--border);
      background: var(--panel);
      border-radius: 16px;
      padding: 14px 14px;
      box-shadow: var(--shadow);
    }}

    .k {{
      font-size: 12px;
      color: var(--muted);
      font-weight: 700;
      letter-spacing: 0.2px;
    }}

    .v {{
      margin-top: 6px;
      font-size: 22px;
      font-weight: 900;
    }}

    h2 {{
      margin: 22px 0 10px;
      font-size: 15px;
      letter-spacing: 0.2px;
    }}

    .charts {{
      border: 1px solid var(--border);
      background: var(--panel);
      border-radius: 16px;
      padding: 14px;
      box-shadow: var(--shadow);
    }}

    .charts-row {{
      display: flex;
      gap: 18px;
      align-items: flex-start;
      flex-wrap: wrap;
    }}

    .chart-box {{
      border: 1px solid var(--border);
      background: var(--panel2);
      border-radius: 16px;
      padding: 12px;
      box-shadow: 0 2px 8px rgba(0,0,0,0.15);
    }}

    .chart-title {{
      font-size: 12px;
      color: var(--muted);
      margin-bottom: 6px;
      font-weight: 700;
    }}

    table {{
      width: 100%;
      border-collapse: collapse;
      border: 1px solid var(--border);
      background: var(--panel);
      border-radius: 16px;
      overflow: hidden;
      box-shadow: var(--shadow);
    }}

    th, td {{
      padding: 12px 12px;
      border-bottom: 1px solid var(--border);
      text-align: left;
      font-size: 13px;
    }}

    th {{
      color: var(--muted);
      font-weight: 800;
      background: rgba(255,255,255,0.03);
      position: sticky;
      top: 0;
      backdrop-filter: blur(6px);
    }}

    tr:nth-child(even) td {{
      background: var(--tableRow);
    }}

    .footer {{
      margin-top: 14px;
      color: var(--muted);
      font-size: 12px;
      text-align: center;
    }}

    @media (max-width: 980px) {{
      .card {{ grid-column: span 6; }}
    }}
    @media (max-width: 620px) {{
      .card {{ grid-column: span 12; }}
      .logo {{ height: 46px; }}
      .title {{ font-size: 16px; }}
    }}
  </style>
</head>
<body>
  <div class="container">

    <div class="header">
      <div class="brand">
        {logo_html}
        <div class="brand-text">
          <h1 class="title">Perfeto Report</h1>
          <div class="subtitle">4-in-1 Testing · API · Load · Performance · Security · {meta}</div>
        </div>
      </div>

      <div class="badges">
        <span class="badge">{html_escape(run_badge)}</span>
        <span class="badge {status_class}">{html_escape(status_text)}</span>
        <button class="toggle" id="themeToggle" type="button">🌙 Dark</button>
      </div>
    </div>

    {summary_block}

    <h2>Charts</h2>
    <div class="charts">
      <div class="charts-row">
        <div class="chart-box">
          <div class="chart-title">Overview</div>
          {pie_html}
        </div>
        <div class="chart-box">
          <div class="chart-title">Latency / Missing headers</div>
          {bar_html}
        </div>
      </div>
    </div>

    <h2>Details</h2>
    {details_html}

    <div class="footer">Generated by Perfeto</div>
  </div>

  <script>
    (function() {{
      const root = document.documentElement;
      const btn = document.getElementById("themeToggle");

      const saved = localStorage.getItem("perfeto_theme");
      if (saved === "light" || saved === "dark") {{
        root.setAttribute("data-theme", saved);
      }} else {{
        root.setAttribute("data-theme", "dark");
      }}

      function syncButton() {{
        const t = root.getAttribute("data-theme") || "dark";
        btn.textContent = (t === "dark") ? "🌙 Dark" : "🌞 Light";
      }}

      btn.addEventListener("click", function() {{
        const t = root.getAttribute("data-theme") || "dark";
        const next = (t === "dark") ? "light" : "dark";
        root.setAttribute("data-theme", next);
        localStorage.setItem("perfeto_theme", next);
        syncButton();
      }});

      syncButton();
    }})();
  </script>
</body>
</html>
"""




# -----------------------------
# CLI Commands
# -----------------------------
def cmd_list(_: argparse.Namespace) -> None:
    ensure_project()
    if not os.path.isfile(COLLECTION_FILE):
        die("No collection imported.")
    coll = read_json(COLLECTION_FILE)
    reqs = coll.get("requests", [])
    print("[perfeto] Requests:")
    for i, r in enumerate(reqs):
        print(f"  [{i}] {r.get('name_path')}")

def cmd_init(_: argparse.Namespace) -> None:
    os.makedirs(PERFETO_DIR, exist_ok=True)
    if not os.path.isfile(ENV_FILE):
        write_json(ENV_FILE, {"base_url": "https://example.com"})
    print("[perfeto] Initialized project in ./.perfeto")
    print(f"[perfeto] Env file: {ENV_FILE}")

def cmd_call(args: argparse.Namespace) -> None:
    ensure_project()
    env = read_json(ENV_FILE) if os.path.isfile(ENV_FILE) else {}

    method = (args.method or "GET").upper().strip()
    url = args.url

    headers: Dict[str, str] = {}
    for h in (args.header or []):
        if ":" not in h:
            die(f"Invalid header format: {h} (expected 'Key: Value')")
        k, v = h.split(":", 1)
        headers[k.strip()] = v.strip()

    req = RequestDef(
        name_path=f"manual::{method} {url}",
        method=method,
        url=url,
        headers=headers,
        body=args.data,
        assertions=parse_assertions(args.assert_str or ""), # pyright: ignore[reportCallIssue]
    )

    res = http_request(req, env, timeout_s=args.timeout) # pyright: ignore[reportCallIssue]

    ok = True
    details = []
    for a in req.assertions: # pyright: ignore[reportAttributeAccessIssue]
        passed, msg = eval_assertion(a, res) # pyright: ignore[reportUndefinedVariable]
        details.append((a.raw, passed, msg))
        if not passed:
            ok = False

    print(f"[perfeto] {method} {url}")
    print(f"[perfeto] Status={res.status} Time={res.elapsed_ms}ms OK={'YES' if ok else 'NO'}")

    for rule, passed, msg in details:
        print(f"  {'✅' if passed else '❌'} {rule} -> {msg}")

    if args.show_body:
        print("\n--- Response body (truncated) ---")
        print((res.text or "")[:4000])

def cmd_security(_: argparse.Namespace) -> None: # pyright: ignore[reportRedeclaration]
    ensure_project()
    if not os.path.isfile(LAST_API_FILE):
        die("No last API run found. Run: python perfeto.py run --collection (or --index/--request)")
    api_run = read_json(LAST_API_FILE)
    sec = security_scan_from_results(api_run)

    json_path, html_path = save_run_and_report(sec, "security")

    write_json(LAST_SECURITY_FILE, sec)
    with open(LAST_SECURITY_REPORT, "w", encoding="utf-8") as f:
        f.write(generate_report(sec))

    print(f"[perfeto] Security report generated.")
    print(f"[perfeto] Saved run: {json_path}")
    print(f"[perfeto] Saved report: {html_path}")
    print(f"[perfeto] Last Security report: {LAST_SECURITY_REPORT}")

SEC_HEADERS = [
    "strict-transport-security",
    "content-security-policy",
    "x-frame-options",
    "x-content-type-options",
    "referrer-policy",
    "permissions-policy"
]

def security_scan_from_results(functional_run: Dict[str, Any]) -> Dict[str, Any]:
    started = now_iso()
    items = functional_run.get("results", [])
    findings = []

    for r in items:
        url = r.get("url") or ""
        headers = r.get("response_headers") or {}
        missing = [h for h in SEC_HEADERS if h not in headers]
        findings.append({
            "name_path": r.get("name_path"),
            "url": url,
            "https": url.lower().startswith("https://"),
            "missing_headers": missing
        })

    total = len(findings)
    https_ok = sum(1 for f in findings if f["https"])
    return {
        "type": "security",
        "started_at": started,
        "finished_at": now_iso(),
        "count": total,
        "https_ok": https_ok,
        "weak_or_missing": sum(1 for f in findings if len(f["missing_headers"]) > 2),
        "findings": findings
    }


def cmd_security(_: argparse.Namespace) -> None:
    ensure_project()
    if not os.path.isfile(LAST_API_FILE):
        die("No last API run found. Run: python perfeto.py run ...")
    api_run = read_json(LAST_API_FILE)
    sec = security_scan_from_results(api_run)

    json_path, html_path = save_run_and_report(sec, "security")

    write_json(LAST_SECURITY_FILE, sec)
    with open(LAST_SECURITY_REPORT, "w", encoding="utf-8") as f:
        f.write(generate_report(sec))

    print("[perfeto] Security report generated.")
    print(f"[perfeto] Saved run: {json_path}")
    print(f"[perfeto] Saved report: {html_path}")
    print(f"[perfeto] Last Security report: {LAST_SECURITY_REPORT}")


def cmd_suite(args: argparse.Namespace) -> None:
    all_reqs, env = load_project_collection_env()

    modes = sum([
        1 if args.collection else 0,
        1 if args.request else 0,
        1 if args.index is not None else 0,
    ])
    if modes != 1:
        die("You must specify exactly one of --collection, --request, or --index")

    sel = select_requests(all_reqs, args.request, args.collection, args.index)

    api = run_functional(sel, env, args.timeout)
    load = run_load(sel, env, args.timeout, args.vus, args.duration)
    sec = security_scan_from_results(api)

    combined = {
        "type": "suite",
        "started_at": api["started_at"],
        "finished_at": now_iso(),
        "api": api,
        "load": load,
        "security": sec
    }

    json_path, html_path = save_run_and_report(combined, "api+load+security")

    write_json(LAST_SUITE_FILE, combined)
    with open(LAST_SUITE_REPORT, "w", encoding="utf-8") as f:
        f.write(generate_report(combined))

    print("[perfeto] Suite finished (api + load + security).")
    print(f"[perfeto] Saved run: {json_path}")
    print(f"[perfeto] Saved report: {html_path}")
    print(f"[perfeto] Last Suite report: {LAST_SUITE_REPORT}")


def cmd_import_postman(args: argparse.Namespace) -> None:
    ensure_project()
    coll = read_json(args.collection)
    reqs = parse_postman_collection(coll)

    # store in our simplified format
    write_json(COLLECTION_FILE, {"imported_at": now_iso(), "requests": [dataclasses.asdict(r) for r in reqs]})
    print(f"[perfeto] Imported {len(reqs)} requests into {COLLECTION_FILE}")

    if args.env:
        env = read_json(args.env)
        write_json(ENV_FILE, env)
        print(f"[perfeto] Stored env into {ENV_FILE}")

    # show a few names
    preview = "\n  - " + "\n  - ".join(r.name_path for r in reqs[:10])
    if len(reqs) > 10:
        preview += "\n  - ... (more)"
    print("[perfeto] Requests preview:" + preview)


def cmd_run(args: argparse.Namespace) -> None:
    all_reqs, env = load_project_collection_env()
    sel = select_requests(all_reqs, args.request, args.collection, getattr(args, "index", None))
    data = run_functional(sel, env, args.timeout)

    # save history (API)
    json_path, html_path = save_run_and_report(data, "api_*")

    # save last API pointers
    write_json(LAST_API_FILE, data)
    with open(LAST_API_REPORT, "w", encoding="utf-8") as f:
        f.write(generate_report(data))

    # keep legacy last_run if you want
    write_json(LAST_RUN_FILE, data)

    print(f"[perfeto] Run finished. Passed={data['passed']} Failed={data['failed']} Total={data['count']}")
    print(f"[perfeto] Saved run: {json_path}")
    print(f"[perfeto] Saved report: {html_path}")
    print(f"[perfeto] Last API report: {LAST_API_REPORT}")


def cmd_load(args: argparse.Namespace) -> None:
    all_reqs, env = load_project_collection_env()

    modes = sum([
        1 if args.collection else 0,
        1 if args.request else 0,
        1 if args.index is not None else 0,
    ])
    if modes != 1:
        die("You must specify exactly one of --collection, --request, or --index")

    sel = select_requests(all_reqs, args.request, args.collection, args.index)
    data = run_load(sel, env, args.timeout, args.vus, args.duration)

    json_path, html_path = save_run_and_report(data, "load_*")

    write_json(LAST_LOAD_FILE, data)
    with open(LAST_LOAD_REPORT, "w", encoding="utf-8") as f:
        f.write(generate_report(data))

    write_json(LAST_RUN_FILE, data)

    print(f"[perfeto] Load finished. Samples={data['samples']} Failed={data['failed']} Avg={data['avg_ms']}ms P95={data['p95_ms']}ms")
    print(f"[perfeto] Saved run: {json_path}")
    print(f"[perfeto] Saved report: {html_path}")
    print(f"[perfeto] Last Load report: {LAST_LOAD_REPORT}")

def cmd_report(_: argparse.Namespace) -> None:
    ensure_project()
    if not os.path.isfile(LAST_RUN_FILE):
        die("No last run found. Run: python perfeto.py run ... OR python perfeto.py load ...")
    data = read_json(LAST_RUN_FILE)
    html = generate_report(data)
    os.makedirs(PERFETO_DIR, exist_ok=True)
    with open(LAST_REPORT_FILE, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"[perfeto] Report generated: {LAST_REPORT_FILE}")
    print("[perfeto] Open it in your browser.")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="perfeto", description="Perfeto v1.0 (MVP)")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("init", help="Initialize a Perfeto project")
    s.set_defaults(func=cmd_init)

    s = sub.add_parser("import-postman", help="Import Postman v2.1 collection")
    s.add_argument("collection", help="Path to Postman collection JSON")
    s.add_argument("--env", help="Path to environment JSON (simple dict or Postman env format)", default=None)
    s.set_defaults(func=cmd_import_postman)

    s = sub.add_parser("run", help="Run functional tests")
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--collection", action="store_true", help="Run whole collection")
    g.add_argument("--request", help="Run a single request by name_path (or a unique substring)")
    s.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_S, help="Timeout seconds per request")
    s.add_argument("--index", type=int, help="Run a single request by index")
    s.set_defaults(func=cmd_run)

    s_load = sub.add_parser("load", help="Run basic load test (threaded)")

    s = sub.add_parser("call", help="Run a single manual HTTP request (GET/POST/PUT/PATCH/DELETE)")
    s.add_argument("--method", default="GET", help="HTTP method")
    s.add_argument("--url", required=True, help="Full URL")
    s.add_argument("--header", action="append", help="Header in 'Key: Value' format (repeatable)")
    s.add_argument("--data", help="Request body (string). For JSON, pass a JSON string.")
    s.add_argument("--assert", dest="assert_str", help="Assertions string (same syntax as x-perfeto-assert)")
    s.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_S, help="Timeout seconds")
    s.add_argument("--show-body", action="store_true", help="Print response body (truncated)")
    s.set_defaults(func=cmd_call)

    s_load.add_argument("--collection", action="store_true", help="Load test whole collection (round robin)")
    s_load.add_argument("--request", help="Load test a single request by name_path (or a unique substring)")
    s_load.add_argument("--index", type=int, help="Load test a single request by index")

    s_load.add_argument("--vus", type=int, default=5, help=f"Virtual users (max {MAX_VUS_CAP})")
    s_load.add_argument("--duration", type=int, default=30, help="Duration seconds")
    s_load.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_S, help="Timeout seconds per request")

    s_load.set_defaults(func=cmd_load)


    s = sub.add_parser("report", help="Generate HTML report from last run")
    s.set_defaults(func=cmd_report)

    s = sub.add_parser("list", help="List imported requests with indexes")
    s.set_defaults(func=cmd_list)
    
    s = sub.add_parser("security", help="Generate a security report from the last API run")
    s.set_defaults(func=cmd_security)

    s = sub.add_parser("suite", help="Run API + Load + Security and generate a combined report")
    s.add_argument("--collection", action="store_true", help="Use whole collection")
    s.add_argument("--request", help="Use a single request by name_path (or unique substring)")
    s.add_argument("--index", type=int, help="Use a single request by index")
    s.add_argument("--vus", type=int, default=5, help=f"Virtual users (max {MAX_VUS_CAP})")
    s.add_argument("--duration", type=int, default=30, help="Duration seconds")
    s.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_S, help="Timeout seconds per request")
    s.set_defaults(func=cmd_suite)

    return p


def main() -> None:
    try:
        parser = build_parser()
        args = parser.parse_args()
        args.func(args)
    except SystemExit:
        raise
    except Exception as e:
        print("[perfeto] Unhandled error:", e, file=sys.stderr)
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
