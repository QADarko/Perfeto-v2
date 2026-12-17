"""
Active security checks: extra requests sent to the target to see how it reacts.
By default only GET requests are probed, so a check cannot create, change or delete data in the target.
With `include_writes` the other methods are probed too: each probe then really performs the request.
"""
from __future__ import annotations

import copy
import json
import re
import socket
import ssl
import time
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple
from urllib.parse import parse_qsl, quote, unquote, urlencode, urlsplit, urlunsplit

from perfeto import http, ssrf
from perfeto.postman import RequestDef
from perfeto.runners import prepare_request

MAX_PROBES = 200  # per run, all checks together
MAX_SILENT_PROBES = 3  # consecutive probes without any answer before giving up

CREDENTIAL_HEADERS = {"authorization", "cookie", "x-api-key", "api-key", "x-auth-token"}
PROBE_ORIGIN = "https://perfeto-probe.example"
REFLECTION_MARKER = "<perfeto-probe>"

DB_ERROR = re.compile(
    r"sql syntax|sqlite error|sqlite3\.|mysql|postgres|npgsql|sqlexception|ora-\d{4,}|syntax error at or near"
    r"|unclosed quotation mark|quoted string not properly terminated",
    re.IGNORECASE,
)
ID_SEGMENT = re.compile(r"^(\d+|[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12})$", re.IGNORECASE)
FUZZ_VALUES = [
    ("an empty value", ""),
    ("a negative number", "-1"),
    ("special characters", "!@#$%^&*()"),
    ("a very long value", "A" * 1000),
]
VERSION = re.compile(r"\d+\.\d+")
SOFTWARE_HEADERS = ["server", "x-powered-by", "x-aspnet-version", "x-aspnetmvc-version", "x-generator"]


class _Stop(Exception):
    """No further probes should be sent; the message says why."""


class _Sender:
    def __init__(self, timeout_s: int) -> None:
        self.timeout_s = timeout_s
        self.sent = 0
        self.silent = 0

    def send(self, method: str, url: str, headers: Dict[str, str], body: Optional[str] = None) -> http.HttpResult:
        if self.sent >= MAX_PROBES:
            raise _Stop(f"Stopped at the limit of {MAX_PROBES} test requests per run.")
        self.sent += 1
        res = http.http_request(method, url, headers, body, self.timeout_s)
        if res.status == 429:
            raise _Stop("Stopped because the API started limiting requests (429).")
        self.silent = self.silent + 1 if res.status is None else 0
        if self.silent >= MAX_SILENT_PROBES:
            raise _Stop("Stopped because the API no longer answered.")
        return res


Change = Callable[[str], str]
Changed = Tuple[str, Optional[str]]  # URL and body


def _json_fields(value: Any, path: Tuple[Any, ...] = ()) -> Iterator[Tuple[Tuple[Any, ...], Any]]:
    """Path and value of every plain value in a JSON body."""
    if isinstance(value, dict):
        for k, v in value.items():
            yield from _json_fields(v, path + (k,))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from _json_fields(v, path + (i,))
    elif path:
        yield path, value


def _with_json_field(data: Any, path: Tuple[Any, ...], old: Any, new: str) -> str:
    out = copy.deepcopy(data)
    parent = out
    for key in path[:-1]:
        parent = parent[key]
    is_number = isinstance(old, (int, float)) and not isinstance(old, bool)
    parent[path[-1]] = int(new) if is_number and re.fullmatch(r"-?\d{1,18}", new) else new
    return json.dumps(out)


def _inputs(req: RequestDef) -> List[Tuple[str, Callable[[Change], Changed]]]:
    """Each changeable input of a request: its name, and a function giving the URL and body with a changed value."""
    parts = urlsplit(req.url)
    out: List[Tuple[str, Callable[[Change], Changed]]] = []

    query = parse_qsl(parts.query, keep_blank_values=True)
    for i, (name, value) in enumerate(query):
        def with_query(change: Change, i: int = i, name: str = name, value: str = value) -> Changed:
            changed = query[:i] + [(name, change(value))] + query[i + 1:]
            return urlunsplit(parts._replace(query=urlencode(changed))), req.body
        out.append((f"Parameter {name}", with_query))

    segments = parts.path.split("/")
    for i, segment in enumerate(segments):
        if not ID_SEGMENT.match(segment):
            continue

        def with_segment(change: Change, i: int = i, segment: str = segment) -> Changed:
            # An empty path segment would address another endpoint.
            changed = segments[:i] + [quote(change(unquote(segment)) or " ", safe="")] + segments[i + 1:]
            return urlunsplit(parts._replace(path="/".join(changed))), req.body
        out.append((f"Parameter {segment} (in the path)", with_segment))

    if not req.body:
        return out
    content_type = next((v for k, v in req.headers.items() if k.lower() == "content-type"), "").lower()
    if "x-www-form-urlencoded" in content_type:
        form = parse_qsl(req.body, keep_blank_values=True)
        for i, (name, value) in enumerate(form):
            def with_form(change: Change, i: int = i, name: str = name, value: str = value) -> Changed:
                return req.url, urlencode(form[:i] + [(name, change(value))] + form[i + 1:])
            out.append((f"Body field {name}", with_form))
        return out
    try:
        data = json.loads(req.body)
    except ValueError:
        return out
    for path, value in _json_fields(data):
        def with_field(change: Change, path: Tuple[Any, ...] = path, value: Any = value) -> Changed:
            return req.url, _with_json_field(data, path, value, change("" if value is None else str(value)))
        out.append((f"Body field {'.'.join(map(str, path))}", with_field))
    return out


def _server_error(res: http.HttpResult, baseline: Dict[str, Any]) -> bool:
    return res.status is not None and res.status >= 500 and int(baseline.get("status") or 0) < 500


def _active_scan(send: _Sender, req: RequestDef, baseline: Dict[str, Any]) -> Iterator[Dict[str, Any]]:
    without = {k: v for k, v in req.headers.items() if k.lower() not in CREDENTIAL_HEADERS}
    if len(without) < len(req.headers) and 200 <= int(baseline.get("status") or 0) < 300:
        res = send.send(req.method, req.url, without, req.body)
        if res.ok:
            yield {
                "title": "Works without sign-in",
                "detail": f"Answered {res.status} with the credentials removed.",
                "owasp": "A01",
            }
    res = send.send(req.method, req.url, {**req.headers, "Origin": PROBE_ORIGIN}, req.body)
    if res.headers.get("access-control-allow-origin") == PROBE_ORIGIN:
        with_login = res.headers.get("access-control-allow-credentials", "").lower() == "true"
        yield {
            "title": "Any website can read the response",
            "detail": "CORS accepts an unknown origin" + (", including the user's cookies." if with_login else "."),
            "owasp": "A05",
        }
    res = send.send("TRACE", req.url, without)
    if res.ok:
        yield {"title": "TRACE method is enabled", "detail": f"Answered {res.status} to a TRACE request.", "owasp": "A05"}


def _injection(send: _Sender, req: RequestDef, baseline: Dict[str, Any]) -> Iterator[Dict[str, Any]]:
    had_db_error = bool(DB_ERROR.search(baseline.get("body_preview") or ""))
    for name, changed in _inputs(req):
        for suffix in ("'", '"', REFLECTION_MARKER):
            url, body = changed(lambda v: v + suffix)
            res = send.send(req.method, url, req.headers, body)
            found = None
            if not had_db_error and DB_ERROR.search(res.body_text):
                found = ("Possible SQL injection", "a database error came back")
            elif _server_error(res, baseline):
                found = ("Input breaks the API", f"the API answered {res.status}")
            elif (
                suffix == REFLECTION_MARKER
                and REFLECTION_MARKER in res.body_text
                and "html" in res.headers.get("content-type", "")
            ):
                found = ("Possible cross-site scripting", "the text came back unescaped in an HTML page")
            if found:
                yield {"title": found[0], "detail": f"{name}: after adding {suffix} {found[1]}.", "owasp": "A03"}
                break


def _fuzzing(send: _Sender, req: RequestDef, baseline: Dict[str, Any]) -> Iterator[Dict[str, Any]]:
    for name, changed in _inputs(req):
        for label, value in FUZZ_VALUES:
            if not value and req.method == "DELETE":
                continue  # an empty filter could delete everything
            url, body = changed(lambda _v: value)
            res = send.send(req.method, url, req.headers, body)
            if _server_error(res, baseline):
                yield {
                    "title": "Unexpected input causes a server error",
                    "detail": f"{name}: {label} gave {res.status}.",
                    "owasp": "A04",
                }
                break


PROBES = {"active_scan": _active_scan, "injection_detection": _injection, "parameter_fuzzing": _fuzzing}


def _check_tls(host: str, port: int) -> Dict[str, Any]:
    out: Dict[str, Any] = {
        "host": host if port == 443 else f"{host}:{port}",
        "valid": None,
        "expired": False,
        "days_remaining": None,
        "error": None,
    }
    try:
        with socket.create_connection((host, port), timeout=5) as sock:
            with ssl.create_default_context().wrap_socket(sock, server_hostname=host) as tls:
                cert = tls.getpeercert() or {}
        out["valid"] = True
        if cert.get("notAfter"):
            out["days_remaining"] = int((ssl.cert_time_to_seconds(cert["notAfter"]) - time.time()) / 86400)
    except ssl.SSLCertVerificationError as e:
        # verify_code 10: the certificate has expired
        out.update(valid=False, expired=e.verify_code == 10, error=e.verify_message)
    except OSError as e:
        out["error"] = f"Could not check: {e}"
    return out


def _tls_validation(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    hosts: Dict[Tuple[str, int], Dict[str, Any]] = {}
    findings: List[Dict[str, Any]] = []
    for r in results:
        url = r.get("url") or ""
        parts = urlsplit(url)
        if parts.scheme.lower() != "https" or not parts.hostname:
            continue
        key = (parts.hostname, parts.port or 443)
        if key in hosts or not ssrf.is_url_allowed(url, allow_private_in_dev=http.private_addresses_allowed())[0]:
            continue
        tls = hosts[key] = _check_tls(*key)
        title, detail = None, None
        if tls["valid"] is False:
            title, detail = ("Expired certificate" if tls["expired"] else "Invalid certificate"), tls["error"]
        elif tls["days_remaining"] is not None and tls["days_remaining"] < 30:
            title, detail = "Certificate expires soon", f"{tls['days_remaining']} days left."
        if title:
            findings.append({"name_path": tls["host"], "url": url, "title": title, "detail": detail, "owasp": "A02"})
    note = None if hosts else "Nothing to check: no request uses HTTPS."
    return {"enabled": True, "hosts": list(hosts.values()), "findings": findings, "note": note}


def _dependency_scan(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    """What can be known from outside: the software and versions the API names in its response headers."""
    seen: Dict[str, Dict[str, Any]] = {}
    for r in results:
        headers = r.get("response_headers") or {}
        for h in SOFTWARE_HEADERS:
            if headers.get(h):
                seen.setdefault(f"{h}: {headers[h]}", r)
    findings = [
        {
            "name_path": r.get("name_path"),
            "url": r.get("url"),
            "title": "Software version is visible",
            "detail": f"{text}. Check this version for known CVEs.",
            "owasp": "A06",
        }
        for text, r in seen.items()
        if VERSION.search(text)
    ]
    return {
        "enabled": True,
        "software": list(seen),
        "findings": findings,
        "note": "Only shows what the API reveals in its headers. Versions are not looked up in a CVE database.",
    }


def run_advanced_checks(
    reqs: List[RequestDef],
    env: Dict[str, Any],
    results: List[Dict[str, Any]],
    advanced: Dict[str, Any],
    timeout_s: int,
    include_writes: bool = False,
) -> Dict[str, Any]:
    """
    Run the selected checks. `results` are the functional results of `reqs`, in the same order, used as the
    normal behaviour to compare with. Every check reports its findings and an optional note; the ones that send
    requests also report requests_sent, checked and skipped.
    """
    out: Dict[str, Any] = {}
    send = _Sender(timeout_s)
    stopped: Optional[str] = None
    for check, probe in PROBES.items():
        if not advanced.get(check):
            continue
        sent_before = send.sent
        checked: List[str] = []
        skipped: List[Dict[str, str]] = []
        findings: List[Dict[str, Any]] = []
        refused = False
        for req, baseline in zip(reqs, results):
            name = req.name_path
            prepared = prepare_request(req, env)
            prepared.method = prepared.method.upper()
            reason = None
            if prepared.method != "GET" and not include_writes:
                reason = f"{req.method.upper()} requests are not probed, because that could change data."
            elif baseline.get("status") is None:
                reason = "The API did not answer."
            elif stopped:
                reason = stopped
            elif check != "active_scan" and not _inputs(prepared):
                reason = "The request has no parameters, ids or body fields to change."
            if reason:
                skipped.append({"name_path": name, "reason": reason})
                continue
            checked.append(name)
            refused = refused or baseline.get("status") in (401, 403)
            try:
                for f in probe(send, prepared, baseline):
                    findings.append({"name_path": name, "url": prepared.url, **f})
            except _Stop as e:
                stopped = str(e)
        notes = [stopped] if stopped else []
        if refused:
            notes.append("Some requests were refused (401 or 403), so these checks could not get past the sign-in.")
        out[check] = {
            "enabled": True,
            "requests_sent": send.sent - sent_before,
            "checked": checked,
            "skipped": skipped,
            "findings": findings,
            "note": " ".join(notes) or None,
        }
    if advanced.get("tls_validation"):
        out["tls_validation"] = _tls_validation(results)
    if advanced.get("dependency_cve_scan"):
        out["dependency_cve_scan"] = _dependency_scan(results)
    return out
