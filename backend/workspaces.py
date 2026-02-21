"""
Workspace persistence and paths. Each user has isolated data under .perfeto/users/<hash>/workspaces/<id>/.
Meta (id, name, user) is in SQLite (backend.db); report/collection files remain on disk.
"""
from __future__ import annotations

import hashlib
import json
import os
from typing import Any, Dict, List

import perfeto
from backend import db

META_FILE = os.path.join(perfeto.PERFETO_DIR, "workspaces_meta.json")
USERS_DIR = os.path.join(perfeto.PERFETO_DIR, "users")
DEFAULT_WORKSPACE_ID = "default"
DEFAULT_WORKSPACE_NAME = "Default"


def _project_root() -> str:
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _user_root(user_email: str) -> str:
    safe = hashlib.sha256(user_email.strip().lower().encode("utf-8")).hexdigest()[:16]
    return os.path.join(_project_root(), USERS_DIR, safe)


def _workspace_dir(user_email: str, workspace_id: str) -> str:
    return os.path.join(_user_root(user_email), "workspaces", workspace_id)


def _ensure_perfeto_dir() -> None:
    root = _project_root()
    perfeto_dir = os.path.join(root, perfeto.PERFETO_DIR)
    os.makedirs(perfeto_dir, exist_ok=True)


def _migrate_workspaces_json_if_present(user_email: str) -> None:
    """One-time: if workspaces_meta.json exists, ensure each workspace for this user exists in DB and dirs."""
    path = os.path.join(_project_root(), META_FILE)
    if not os.path.isfile(path):
        db.workspace_ensure_default(user_email, DEFAULT_WORKSPACE_ID, DEFAULT_WORKSPACE_NAME)
        _ensure_workspace_dirs(user_email, DEFAULT_WORKSPACE_ID)
        return
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        db.workspace_ensure_default(user_email, DEFAULT_WORKSPACE_ID, DEFAULT_WORKSPACE_NAME)
        return
    workspaces = data.get("workspaces") or []
    for w in workspaces:
        if w.get("user_email") != user_email:
            continue
        wid = w.get("id")
        name = w.get("name") or "Unnamed"
        if not wid:
            continue
        db.workspace_ensure_default(user_email, default_id=wid, default_name=name)
        _ensure_workspace_dirs(user_email, wid)
    db.workspace_ensure_default(user_email, DEFAULT_WORKSPACE_ID, DEFAULT_WORKSPACE_NAME)
    _ensure_workspace_dirs(user_email, DEFAULT_WORKSPACE_ID)


def list_workspaces(user_email: str) -> List[Dict[str, Any]]:
    _migrate_workspaces_json_if_present(user_email)
    db.workspace_ensure_default(user_email, DEFAULT_WORKSPACE_ID, DEFAULT_WORKSPACE_NAME)
    items = db.workspace_list(user_email)
    if not any(w["id"] == DEFAULT_WORKSPACE_ID for w in items):
        items.insert(0, {"id": DEFAULT_WORKSPACE_ID, "name": DEFAULT_WORKSPACE_NAME})
    return items


def create_workspace(user_email: str, name: str) -> Dict[str, Any]:
    result = db.workspace_create(user_email, name or "Unnamed")
    ws_dir = _workspace_dir(user_email, result["id"])
    os.makedirs(ws_dir, exist_ok=True)
    os.makedirs(os.path.join(ws_dir, "reports"), exist_ok=True)
    return result


def get_reports_dir(workspace_id: str | None, user_email: str) -> str:
    wid = workspace_id or DEFAULT_WORKSPACE_ID
    if not user_can_access_workspace(user_email, wid):
        raise ValueError(f"Access denied to workspace {wid}")
    return os.path.join(_workspace_dir(user_email, wid), "reports")


def get_collection_file(workspace_id: str | None, user_email: str) -> str:
    wid = workspace_id or DEFAULT_WORKSPACE_ID
    if not user_can_access_workspace(user_email, wid):
        raise ValueError(f"Access denied to workspace {wid}")
    return os.path.join(_workspace_dir(user_email, wid), "collection.json")


def get_env_file(workspace_id: str | None, user_email: str) -> str:
    wid = workspace_id or DEFAULT_WORKSPACE_ID
    if not user_can_access_workspace(user_email, wid):
        raise ValueError(f"Access denied to workspace {wid}")
    return os.path.join(_workspace_dir(user_email, wid), "env.json")


def get_integrations_file(workspace_id: str | None, user_email: str) -> str:
    wid = workspace_id or DEFAULT_WORKSPACE_ID
    if not user_can_access_workspace(user_email, wid):
        raise ValueError(f"Access denied to workspace {wid}")
    return os.path.join(_workspace_dir(user_email, wid), "integrations.json")


def get_schedules_file(workspace_id: str | None, user_email: str) -> str:
    wid = workspace_id or DEFAULT_WORKSPACE_ID
    if not user_can_access_workspace(user_email, wid):
        raise ValueError(f"Access denied to workspace {wid}")
    return os.path.join(_workspace_dir(user_email, wid), "schedules.json")


def ensure_default_workspace_for_user(user_email: str) -> None:
    _migrate_workspaces_json_if_present(user_email)
    db.workspace_ensure_default(user_email, DEFAULT_WORKSPACE_ID, DEFAULT_WORKSPACE_NAME)
    _ensure_workspace_dirs(user_email, DEFAULT_WORKSPACE_ID)


def _ensure_workspace_dirs(user_email: str, workspace_id: str) -> None:
    ws_dir = _workspace_dir(user_email, workspace_id)
    os.makedirs(ws_dir, exist_ok=True)
    os.makedirs(os.path.join(ws_dir, "reports"), exist_ok=True)


def user_can_access_workspace(user_email: str, workspace_id: str) -> bool:
    if not workspace_id:
        return False
    return db.workspace_user_has_access(user_email, workspace_id)
