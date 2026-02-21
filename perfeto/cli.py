# CLI for Perfeto (run via python -m perfeto or perfeto command)
from __future__ import annotations

import argparse
import dataclasses
import os
import sys
import traceback
from typing import Dict

from perfeto.core import (
    COLLECTION_FILE,
    DEFAULT_TIMEOUT_S,
    ENV_FILE,
    LAST_API_FILE,
    LAST_API_REPORT,
    LAST_LOAD_FILE,
    LAST_LOAD_REPORT,
    LAST_REPORT_FILE,
    LAST_RUN_FILE,
    LAST_SECURITY_FILE,
    LAST_SECURITY_REPORT,
    LAST_SUITE_FILE,
    LAST_SUITE_REPORT,
    MAX_VUS_CAP,
    PERFETO_DIR,
    RequestDef,
    die,
    ensure_project,
    generate_report,
    http_request,
    load_project_collection_env,
    now_iso,
    parse_assertions,
    parse_postman_collection,
    prepare_request,
    read_json,
    run_assertions,
    run_functional,
    run_load,
    save_run_and_report,
    security_scan_from_results,
    select_requests,
    write_json,
)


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
    )
    assertions = parse_assertions(args.assert_str or "")
    pr = prepare_request(req, env)
    res = http_request(pr.method, pr.url, pr.headers, pr.body, args.timeout)

    ok, detail_list = run_assertions(res, assertions)
    details = [(d.get("type", ""), d.get("ok", False), d.get("message", "")) for d in detail_list]

    print(f"[perfeto] {method} {url}")
    print(f"[perfeto] Status={res.status} Time={res.elapsed_ms}ms OK={'YES' if ok else 'NO'}")

    for rule, passed, msg in details:
        print(f"  {'✅' if passed else '❌'} {rule} -> {msg}")
    if not details:
        print("  (no assertions)")

    if args.show_body:
        print("\n--- Response body (truncated) ---")
        print((res.body_text or "")[:4000])


def cmd_security(_: argparse.Namespace) -> None:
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


def cmd_suite(args: argparse.Namespace) -> None:
    all_reqs, env, collection_checks = load_project_collection_env()

    modes = sum([
        1 if args.collection else 0,
        1 if args.request else 0,
        1 if args.index is not None else 0,
    ])
    if modes != 1:
        die("You must specify exactly one of --collection, --request, or --index")

    sel = select_requests(all_reqs, args.request, args.collection, args.index)

    api = run_functional(sel, env, args.timeout, collection_checks=collection_checks)
    load = run_load(
        sel,
        env,
        args.timeout,
        args.vus,
        args.duration,
        ramp_up_s=getattr(args, "ramp_up_s", 0) or 0,
    )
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

    write_json(COLLECTION_FILE, {"imported_at": now_iso(), "requests": [dataclasses.asdict(r) for r in reqs]})
    print(f"[perfeto] Imported {len(reqs)} requests into {COLLECTION_FILE}")

    if args.env:
        env = read_json(args.env)
        write_json(ENV_FILE, env)
        print(f"[perfeto] Stored env into {ENV_FILE}")

    preview = "\n  - " + "\n  - ".join(r.name_path for r in reqs[:10])
    if len(reqs) > 10:
        preview += "\n  - ... (more)"
    print("[perfeto] Requests preview:" + preview)


def cmd_run(args: argparse.Namespace) -> None:
    all_reqs, env, collection_checks = load_project_collection_env()
    sel = select_requests(all_reqs, args.request, args.collection, getattr(args, "index", None))
    data = run_functional(sel, env, args.timeout, collection_checks=collection_checks)

    json_path, html_path = save_run_and_report(data, "api_*")

    write_json(LAST_API_FILE, data)
    with open(LAST_API_REPORT, "w", encoding="utf-8") as f:
        f.write(generate_report(data))

    write_json(LAST_RUN_FILE, data)

    print(f"[perfeto] Run finished. Passed={data['passed']} Failed={data['failed']} Total={data['count']}")
    print(f"[perfeto] Saved run: {json_path}")
    print(f"[perfeto] Saved report: {html_path}")
    print(f"[perfeto] Last API report: {LAST_API_REPORT}")


def cmd_load(args: argparse.Namespace) -> None:
    all_reqs, env, _ = load_project_collection_env()

    modes = sum([
        1 if args.collection else 0,
        1 if args.request else 0,
        1 if args.index is not None else 0,
    ])
    if modes != 1:
        die("You must specify exactly one of --collection, --request, or --index")

    sel = select_requests(all_reqs, args.request, args.collection, args.index)
    weights = None
    if getattr(args, "weights", None):
        try:
            weights = [int(x.strip()) for x in args.weights.split(",") if x.strip()]
            if len(weights) != len(sel):
                weights = None  # must match request count
        except ValueError:
            weights = None
    data = run_load(
        sel,
        env,
        args.timeout,
        args.vus,
        args.duration,
        ramp_up_s=getattr(args, "ramp_up_s", 0) or 0,
        think_time_ms=getattr(args, "think_time_ms", None),
        think_time_min_ms=getattr(args, "think_time_min_ms", None),
        think_time_max_ms=getattr(args, "think_time_max_ms", None),
        weights=weights,
    )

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
    s_load.add_argument("--ramp-up", type=int, default=0, dest="ramp_up_s", help="Ramp-up seconds")
    s_load.add_argument("--think-time", type=int, default=None, dest="think_time_ms", help="Fixed think time (ms) after each request")
    s_load.add_argument("--think-time-min", type=int, default=None, help="Min think time (ms)")
    s_load.add_argument("--think-time-max", type=int, default=None, help="Max think time (ms)")
    s_load.add_argument("--weights", type=str, default=None, help="Comma-separated weights per request (e.g. 1,2,1)")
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
