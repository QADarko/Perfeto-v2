# Shared utilities: paths, I/O, env, time.
from __future__ import annotations

import base64
import datetime as dt
import json
import os
import re
import sys
from typing import Any, Dict, NoReturn, Optional, Tuple

PERFETO_DIR = ".perfeto"
COLLECTION_FILE = os.path.join(PERFETO_DIR, "collection.json")
ENV_FILE = os.path.join(PERFETO_DIR, "env.json")
LAST_RUN_FILE = os.path.join(PERFETO_DIR, "last_run.json")
LAST_REPORT_FILE = os.path.join(PERFETO_DIR, "last_report.html")
REPORTS_DIR = "reports"
WORKSPACES_DIR = os.path.join(PERFETO_DIR, "workspaces")

LAST_API_FILE = os.path.join(PERFETO_DIR, "last_api.json")
LAST_LOAD_FILE = os.path.join(PERFETO_DIR, "last_load.json")
LAST_SECURITY_FILE = os.path.join(PERFETO_DIR, "last_security.json")
LAST_SUITE_FILE = os.path.join(PERFETO_DIR, "last_suite.json")
LAST_API_REPORT = os.path.join(PERFETO_DIR, "last_api_report.html")
LAST_LOAD_REPORT = os.path.join(PERFETO_DIR, "last_load_report.html")
LAST_SECURITY_REPORT = os.path.join(PERFETO_DIR, "last_security_report.html")
LAST_SUITE_REPORT = os.path.join(PERFETO_DIR, "last_suite_report.html")

DEFAULT_TIMEOUT_S = 30
MAX_VUS_CAP = 20
MAX_DURATION_CAP = 600  # 10 minutes total for all stages
MAX_RPS_CAP = 1000      # max target RPS per stage (safety)

VAR_PATTERN = re.compile(r"{{\s*([A-Za-z0-9_.-]+)\s*}}")
_VAR_RE = re.compile(r"\{\{([A-Za-z0-9_.-]+)\}\}")


def get_workspace_paths(
    workspace_id: Optional[str] = None, environment: Optional[str] = None
) -> Tuple[str, str, str]:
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


def die(msg: str, code: int = 2) -> NoReturn:
    print(f"[perfeto] {msg}", file=sys.stderr)
    raise SystemExit(code)


def ensure_project() -> None:
    if not os.path.isdir(PERFETO_DIR):
        die("Not a Perfeto project. Run: python perfeto.py init")


def read_json(path: str) -> Any:
    if os.path.isdir(path):
        raise IsADirectoryError(f"Expected a file, not a directory: {path}")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path: str, data: Any) -> None:
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def read_file_b64(path: str) -> Optional[str]:
    try:
        with open(path, "rb") as f:
            return base64.b64encode(f.read()).decode("ascii")
    except Exception:
        return None


def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def ts_for_filename() -> str:
    return dt.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")


def render_template(s: Optional[str], env: Dict[str, Any]) -> Optional[str]:
    if s is None:
        return None
    def repl(m: re.Match) -> str:
        key = m.group(1)
        val = env.get(key)
        return "" if val is None else str(val)
    return _VAR_RE.sub(repl, s)


def resolve_vars(text: str, env: Dict[str, Any]) -> str:
    if not isinstance(text, str):
        return text
    def repl(m: re.Match) -> str:
        key = m.group(1)
        val = env.get(key)
        return str(val) if val is not None else m.group(0)
    return VAR_PATTERN.sub(repl, text)


def flatten_env(env: Dict[str, Any]) -> Dict[str, Any]:
    if "values" in env and isinstance(env["values"], list):
        out: Dict[str, Any] = {}
        for item in env["values"]:
            if isinstance(item, dict) and "key" in item:
                out[item["key"]] = item.get("value")
        return out
    return env
