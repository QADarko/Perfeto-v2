"""
Workspace persistence and paths. Workspaces are stored under .perfeto/workspaces/{id}/.
Meta (id, name, user) is in .perfeto/workspaces_meta.json.
"""
from __future__ import annotations

import json
import os
import uuid
from typing import Any, Dict, List

import perfeto

META_FILE = os.path.join(perfeto.PERFETO_DIR, "workspaces_meta.json")
DEFAULT_WORKSPACE_ID = "default"
DEFAULT_WORKSPACE_NAME = "Default"


def _project_root() -> str:
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _meta_path() -> str:
    return os.path.join(_project_root(), META_FILE)


def _ensure_perfeto_dir() -> None:
    root = _project_root()
    perfeto_dir = os.path.join(root, perfeto.PERFETO_DIR)
    os.makedirs(perfeto_dir, exist_ok=True)


def _load_meta() -> Dict[str, Any]:
    path = _meta_path()
    if not os.path.isfile(path):
        return {"workspaces": []}
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"workspaces": []}


def _save_meta(data: Dict[str, Any]) -> None:
    _ensure_perfeto_dir()
    path = _meta_path()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def list_workspaces(user_email: str) -> List[Dict[str, Any]]:
    """Return workspaces owned by the user: [{ "id", "name" }, ...]."""
    meta = _load_meta()
    workspaces = meta.get("workspaces") or []
    out = [
        {"id": w["id"], "name": w["name"]}
        for w in workspaces
        if w.get("user_email") == user_email
    ]
    if not any(w["id"] == DEFAULT_WORKSPACE_ID for w in out):
        out.insert(0, {"id": DEFAULT_WORKSPACE_ID, "name": DEFAULT_WORKSPACE_NAME})
    return out


def create_workspace(user_email: str, name: str) -> Dict[str, Any]:
    """Create a workspace; ensure its directory exists. Returns { "id", "name" }."""
    meta = _load_meta()
    workspaces = meta.get("workspaces") or []
    wid = str(uuid.uuid4())[:8]
    workspaces.append({"id": wid, "name": name or "Unnamed", "user_email": user_email})
    meta["workspaces"] = workspaces
    _save_meta(meta)

    root = _project_root()
    ws_dir = os.path.join(root, perfeto.WORKSPACES_DIR, wid)
    os.makedirs(ws_dir, exist_ok=True)
    os.makedirs(os.path.join(ws_dir, "reports"), exist_ok=True)

    return {"id": wid, "name": name or "Unnamed"}


def get_reports_dir(workspace_id: str | None) -> str:
    """Resolve reports directory for the workspace (absolute path)."""
    coll, env, reports_dir = perfeto.get_workspace_paths(workspace_id or DEFAULT_WORKSPACE_ID)
    root = _project_root()
    if os.path.isabs(reports_dir):
        return reports_dir
    return os.path.join(root, reports_dir)


def get_collection_file(workspace_id: str | None) -> str:
    """Resolve collection.json path for the workspace (absolute)."""
    coll, _, _ = perfeto.get_workspace_paths(workspace_id or DEFAULT_WORKSPACE_ID)
    root = _project_root()
    if os.path.isabs(coll):
        return coll
    return os.path.join(root, coll)


def get_env_file(workspace_id: str | None) -> str:
    """Resolve env.json path for the workspace (absolute)."""
    _, env, _ = perfeto.get_workspace_paths(workspace_id or DEFAULT_WORKSPACE_ID)
    root = _project_root()
    if os.path.isabs(env):
        return env
    return os.path.join(root, env)


def ensure_default_workspace_for_user(user_email: str) -> None:
    """Ensure the default workspace exists in meta for this user (idempotent)."""
    meta = _load_meta()
    workspaces = list(meta.get("workspaces") or [])
    if any(w.get("id") == DEFAULT_WORKSPACE_ID and w.get("user_email") == user_email for w in workspaces):
        return
    workspaces.append({"id": DEFAULT_WORKSPACE_ID, "name": DEFAULT_WORKSPACE_NAME, "user_email": user_email})
    meta["workspaces"] = workspaces
    _save_meta(meta)


def user_can_access_workspace(user_email: str, workspace_id: str) -> bool:
    """
    Return True only if the workspace belongs to the user.
    Used to enforce authorization before any workspace-scoped operation.
    """
    if not workspace_id:
        return False
    meta = _load_meta()
    for w in meta.get("workspaces") or []:
        if w.get("id") == workspace_id and w.get("user_email") == user_email:
            return True
    return False
