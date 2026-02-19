"""
SQLite persistence for users, workspaces, and run metadata.
Replaces JSON files: users.json, workspaces_meta.json; run metadata stored alongside file-based reports.
"""
from __future__ import annotations

import json
import os
import sqlite3
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

import perfeto

# Database path: .perfeto/perfeto.db (same directory as legacy users.json)
def _db_path() -> str:
    root = Path(__file__).resolve().parent.parent
    return str(root / perfeto.PERFETO_DIR / "perfeto.db")


def _get_conn() -> sqlite3.Connection:
    path = _db_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            email TEXT PRIMARY KEY,
            hashed_password TEXT NOT NULL,
            created_at TEXT DEFAULT (datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS runs (
            id TEXT PRIMARY KEY,
            workspace_id TEXT NOT NULL,
            user_email TEXT NOT NULL,
            run_type TEXT NOT NULL,
            started_at TEXT,
            finished_at TEXT,
            json_path TEXT,
            html_path TEXT,
            status TEXT,
            created_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY (user_email) REFERENCES users(email)
        );
        CREATE INDEX IF NOT EXISTS idx_runs_workspace ON runs(workspace_id);
        CREATE INDEX IF NOT EXISTS idx_runs_user ON runs(user_email);
    """)
    # Audit columns on runs (who, targets, params) - add if missing
    cur = conn.execute("PRAGMA table_info(runs)")
    cols = {row[1] for row in cur.fetchall()}
    if "targets" not in cols:
        conn.execute("ALTER TABLE runs ADD COLUMN targets TEXT")
    if "params" not in cols:
        conn.execute("ALTER TABLE runs ADD COLUMN params TEXT")
    conn.commit()
    # Workspaces: composite PK (user_email, id) so each user can have their own "default" workspace
    cur = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='workspaces'")
    if not cur.fetchone():
        conn.execute("""
            CREATE TABLE workspaces (
                user_email TEXT NOT NULL,
                id TEXT NOT NULL,
                name TEXT NOT NULL,
                created_at TEXT DEFAULT (datetime('now')),
                PRIMARY KEY (user_email, id)
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_workspaces_user ON workspaces(user_email)")
        conn.commit()
    else:
        # Migrate from old schema (id as sole PK) to composite (user_email, id) if needed
        cur = conn.execute("PRAGMA table_info(workspaces)")
        info = cur.fetchall()
        pk_cols = sorted([row[1] for row in info if row[5]])  # sort for consistent comparison
        if pk_cols == ["id"]:
            conn.execute("""
                CREATE TABLE workspaces_new (
                    user_email TEXT NOT NULL,
                    id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    created_at TEXT DEFAULT (datetime('now')),
                    PRIMARY KEY (user_email, id)
                )
            """)
            conn.execute("""
                INSERT OR REPLACE INTO workspaces_new (user_email, id, name, created_at)
                SELECT user_email, id, name, created_at FROM workspaces
            """)
            conn.execute("DROP TABLE workspaces")
            conn.execute("ALTER TABLE workspaces_new RENAME TO workspaces")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_workspaces_user ON workspaces(user_email)")
            conn.commit()


def get_connection() -> sqlite3.Connection:
    conn = _get_conn()
    init_schema(conn)
    return conn


# ---------------------------------------------------------------------------
# Users (replaces auth.py JSON)
# ---------------------------------------------------------------------------
def user_get(email: str) -> Optional[Dict[str, Any]]:
    email = email.strip().lower()
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT email, hashed_password FROM users WHERE email = ?", (email,)
        ).fetchone()
        if row is None:
            return None
        return {"email": row["email"], "hashed_password": row["hashed_password"]}
    finally:
        conn.close()


def user_create(email: str, hashed_password: str) -> None:
    email = email.strip().lower()
    conn = get_connection()
    try:
        conn.execute(
            "INSERT INTO users (email, hashed_password) VALUES (?, ?)",
            (email, hashed_password),
        )
        conn.commit()
    finally:
        conn.close()


def user_list_all() -> Dict[str, Dict[str, Any]]:
    """Return all users as dict keyed by email (for migration/backward compat)."""
    conn = get_connection()
    try:
        rows = conn.execute("SELECT email, hashed_password FROM users").fetchall()
        return {row["email"]: {"email": row["email"], "hashed_password": row["hashed_password"]} for row in rows}
    finally:
        conn.close()


def user_migrate_from_json(users_dict: Dict[str, Dict[str, Any]]) -> int:
    """Insert users from legacy JSON; returns count inserted. Skips existing."""
    conn = get_connection()
    count = 0
    try:
        for email, data in users_dict.items():
            email = email.strip().lower()
            hp = data.get("hashed_password")
            if not hp:
                continue
            try:
                conn.execute(
                    "INSERT OR IGNORE INTO users (email, hashed_password) VALUES (?, ?)",
                    (email, hp),
                )
                if conn.total_changes:
                    count += 1
            except Exception:
                pass
        conn.commit()
    finally:
        conn.close()
    return count


# ---------------------------------------------------------------------------
# Workspaces (replaces workspaces_meta.json)
# ---------------------------------------------------------------------------
def workspace_list(user_email: str) -> List[Dict[str, Any]]:
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT id, name FROM workspaces WHERE user_email = ? ORDER BY created_at",
            (user_email.strip().lower(),),
        ).fetchall()
        return [{"id": r["id"], "name": r["name"]} for r in rows]
    finally:
        conn.close()


def workspace_create(user_email: str, name: str) -> Dict[str, Any]:
    user_email = user_email.strip().lower()
    wid = str(uuid.uuid4())[:16]
    conn = get_connection()
    try:
        conn.execute(
            "INSERT INTO workspaces (id, name, user_email) VALUES (?, ?, ?)",
            (wid, name or "Unnamed", user_email),
        )
        conn.commit()
    finally:
        conn.close()
    return {"id": wid, "name": name or "Unnamed"}


def workspace_user_has_access(user_email: str, workspace_id: str) -> bool:
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT 1 FROM workspaces WHERE id = ? AND user_email = ?",
            (workspace_id, user_email.strip().lower()),
        ).fetchone()
        return row is not None
    finally:
        conn.close()


def workspace_ensure_default(user_email: str, default_id: str = "default", default_name: str = "Default") -> None:
    """Ensure a workspace row exists (idempotent). Used for default and for migration."""
    conn = get_connection()
    try:
        existing = conn.execute(
            "SELECT 1 FROM workspaces WHERE id = ? AND user_email = ?",
            (default_id, user_email.strip().lower()),
        ).fetchone()
        if existing:
            return
        conn.execute(
            "INSERT INTO workspaces (id, name, user_email) VALUES (?, ?, ?)",
            (default_id, default_name, user_email.strip().lower()),
        )
        conn.commit()
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Runs (metadata only; report files stay on disk)
# ---------------------------------------------------------------------------
def run_insert(
    workspace_id: str,
    user_email: str,
    run_type: str,
    started_at: Optional[str],
    finished_at: Optional[str],
    json_path: Optional[str],
    html_path: Optional[str],
    status: Optional[str],
    *,
    targets: Optional[str] = None,
    params: Optional[str] = None,
) -> str:
    """Insert run metadata. targets: e.g. collection name or URL; params: JSON of mode, vus, duration, timeout."""
    run_id = str(uuid.uuid4())[:16]
    conn = get_connection()
    try:
        conn.execute(
            """INSERT INTO runs (id, workspace_id, user_email, run_type, started_at, finished_at, json_path, html_path, status, targets, params)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (run_id, workspace_id, user_email.strip().lower(), run_type, started_at, finished_at, json_path, html_path, status, targets, params),
        )
        conn.commit()
    finally:
        conn.close()
    return run_id


def run_list(workspace_id: str, user_email: str, limit: int = 100) -> List[Dict[str, Any]]:
    conn = get_connection()
    try:
        rows = conn.execute(
            """SELECT id, run_type, started_at, finished_at, json_path, html_path, status
               FROM runs WHERE workspace_id = ? AND user_email = ? ORDER BY created_at DESC LIMIT ?""",
            (workspace_id, user_email.strip().lower(), limit),
        ).fetchall()
        return [
            {
                "id": r["id"],
                "type": r["run_type"],
                "started_at": r["started_at"],
                "finished_at": r["finished_at"],
                "json_path": r["json_path"],
                "html_path": r["html_path"],
                "status": r["status"],
            }
            for r in rows
        ]
    finally:
        conn.close()
