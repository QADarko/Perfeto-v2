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
    # Optional user profile columns (added lazily so existing installs keep working)
    cur = conn.execute("PRAGMA table_info(users)")
    user_cols = {row[1] for row in cur.fetchall()}
    if "first_name" not in user_cols:
        conn.execute("ALTER TABLE users ADD COLUMN first_name TEXT")
    if "last_name" not in user_cols:
        conn.execute("ALTER TABLE users ADD COLUMN last_name TEXT")
    if "gender" not in user_cols:
        conn.execute("ALTER TABLE users ADD COLUMN gender TEXT")
    if "phone" not in user_cols:
        conn.execute("ALTER TABLE users ADD COLUMN phone TEXT")
    if "avatar_url" not in user_cols:
        conn.execute("ALTER TABLE users ADD COLUMN avatar_url TEXT")
    # Audit columns on runs (who, targets, params) - add if missing
    cur = conn.execute("PRAGMA table_info(runs)")
    cols = {row[1] for row in cur.fetchall()}
    if "targets" not in cols:
        conn.execute("ALTER TABLE runs ADD COLUMN targets TEXT")
    if "params" not in cols:
        conn.execute("ALTER TABLE runs ADD COLUMN params TEXT")
    if "state" not in cols:
        conn.execute("ALTER TABLE runs ADD COLUMN state TEXT DEFAULT 'completed'")
    if "source" not in cols:
        conn.execute("ALTER TABLE runs ADD COLUMN source TEXT DEFAULT 'manual'")
    conn.commit()
    # Idempotency for scheduled runs: one trigger per (schedule_id, time window)
    cur = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='schedule_triggers'")
    if not cur.fetchone():
        conn.execute("""
            CREATE TABLE schedule_triggers (
                user_email TEXT NOT NULL,
                workspace_id TEXT NOT NULL,
                schedule_id TEXT NOT NULL,
                scheduled_at_utc TEXT NOT NULL,
                created_at TEXT DEFAULT (datetime('now')),
                PRIMARY KEY (user_email, workspace_id, schedule_id, scheduled_at_utc)
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_schedule_triggers_lookup ON schedule_triggers(schedule_id, scheduled_at_utc)")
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
    # API keys for CI / integrations (key_hash = SHA-256 of the secret key)
    cur = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='api_keys'")
    if not cur.fetchone():
        conn.execute("""
            CREATE TABLE api_keys (
                id TEXT PRIMARY KEY,
                user_email TEXT NOT NULL,
                key_hash TEXT NOT NULL,
                name TEXT NOT NULL,
                created_at TEXT DEFAULT (datetime('now')),
                FOREIGN KEY (user_email) REFERENCES users(email)
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_api_keys_user ON api_keys(user_email)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_api_keys_hash ON api_keys(key_hash)")
        conn.commit()
    # Agent tokens (for private load agents; token bound to workspace)
    cur = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='agent_tokens'")
    if not cur.fetchone():
        conn.execute("""
            CREATE TABLE agent_tokens (
                id TEXT PRIMARY KEY,
                workspace_id TEXT NOT NULL,
                user_email TEXT NOT NULL,
                token_hash TEXT NOT NULL,
                name TEXT NOT NULL,
                created_at TEXT DEFAULT (datetime('now'))
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_agent_tokens_workspace ON agent_tokens(workspace_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_agent_tokens_hash ON agent_tokens(token_hash)")
        conn.commit()
    # Jobs (control plane dispatches; agent pulls and pushes results)
    cur = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='jobs'")
    if not cur.fetchone():
        conn.execute("""
            CREATE TABLE jobs (
                id TEXT PRIMARY KEY,
                workspace_id TEXT NOT NULL,
                user_email TEXT NOT NULL,
                payload TEXT NOT NULL,
                state TEXT NOT NULL DEFAULT 'queued',
                agent_id TEXT,
                run_id TEXT,
                created_at TEXT DEFAULT (datetime('now')),
                updated_at TEXT DEFAULT (datetime('now')),
                started_at TEXT,
                finished_at TEXT,
                error_message TEXT
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_jobs_workspace_state ON jobs(workspace_id, state)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_jobs_user ON jobs(user_email)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_jobs_agent ON jobs(agent_id)")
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
            "SELECT email, hashed_password, first_name, last_name, gender, phone, avatar_url FROM users WHERE email = ?",
            (email,),
        ).fetchone()
        if row is None:
            return None
        return {
            "email": row["email"],
            "hashed_password": row["hashed_password"],
            "first_name": row["first_name"],
            "last_name": row["last_name"],
            "gender": row["gender"],
            "phone": row["phone"],
            "avatar_url": row["avatar_url"],
        }
    finally:
        conn.close()


def user_create(
    email: str,
    hashed_password: str,
    *,
    first_name: Optional[str] = None,
    last_name: Optional[str] = None,
    gender: Optional[str] = None,
    phone: Optional[str] = None,
    avatar_url: Optional[str] = None,
) -> None:
    email = email.strip().lower()
    first_name = (first_name or "").strip() or None
    last_name = (last_name or "").strip() or None
    gender = (gender or "").strip() or None
    phone = (phone or "").strip() or None
    avatar_url = (avatar_url or "").strip() or None
    conn = get_connection()
    try:
        conn.execute(
            "INSERT INTO users (email, hashed_password, first_name, last_name, gender, phone, avatar_url) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (email, hashed_password, first_name, last_name, gender, phone, avatar_url),
        )
        conn.commit()
    finally:
        conn.close()


def user_list_all() -> Dict[str, Dict[str, Any]]:
    """Return all users as dict keyed by email (for migration/backward compat)."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT email, hashed_password, first_name, last_name, gender, phone, avatar_url FROM users"
        ).fetchall()
        return {
            row["email"]: {
                "email": row["email"],
                "hashed_password": row["hashed_password"],
                "first_name": row["first_name"],
                "last_name": row["last_name"],
                "gender": row["gender"],
                "phone": row["phone"],
                "avatar_url": row["avatar_url"],
            }
            for row in rows
        }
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


def workspace_list_all() -> List[Dict[str, Any]]:
    """List all (user_email, workspace_id) for scheduler to iterate workspaces."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT user_email, id AS workspace_id FROM workspaces ORDER BY user_email, id",
        ).fetchall()
        return [{"user_email": r["user_email"], "workspace_id": r["workspace_id"]} for r in rows]
    finally:
        conn.close()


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


def schedule_trigger_register(user_email: str, workspace_id: str, schedule_id: str, scheduled_at_utc: str) -> bool:
    """Register a trigger for idempotency. Returns True if inserted, False if already exists (duplicate)."""
    conn = get_connection()
    try:
        conn.execute(
            """INSERT INTO schedule_triggers (user_email, workspace_id, schedule_id, scheduled_at_utc)
               VALUES (?, ?, ?, ?)""",
            (user_email.strip().lower(), workspace_id, schedule_id, scheduled_at_utc),
        )
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        conn.rollback()
        return False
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
    state: Optional[str] = "completed",
    run_id: Optional[str] = None,
    source: Optional[str] = "manual",
) -> str:
    """Insert run metadata. state: queued|running|completed|failed. source: manual|scheduled."""
    rid = run_id or str(uuid.uuid4())[:16]
    conn = get_connection()
    try:
        cur = conn.execute("PRAGMA table_info(runs)")
        cols = {row[1] for row in cur.fetchall()}
        if "source" in cols:
            conn.execute(
                """INSERT INTO runs (id, workspace_id, user_email, run_type, started_at, finished_at, json_path, html_path, status, targets, params, state, source)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (rid, workspace_id, user_email.strip().lower(), run_type, started_at, finished_at, json_path, html_path, status, targets, params, state or "completed", source or "manual"),
            )
        else:
            conn.execute(
                """INSERT INTO runs (id, workspace_id, user_email, run_type, started_at, finished_at, json_path, html_path, status, targets, params, state)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (rid, workspace_id, user_email.strip().lower(), run_type, started_at, finished_at, json_path, html_path, status, targets, params, state or "completed"),
            )
        conn.commit()
    finally:
        conn.close()
    return rid


def run_get(run_id: str) -> Optional[Dict[str, Any]]:
    """Get a single run by id."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT id, workspace_id, user_email, run_type, started_at, finished_at, json_path, html_path, status, targets, params, state FROM runs WHERE id = ?",
            (run_id,),
        ).fetchone()
        if not row:
            return None
        return dict(row)
    finally:
        conn.close()


def run_update(
    run_id: str,
    *,
    state: Optional[str] = None,
    started_at: Optional[str] = None,
    finished_at: Optional[str] = None,
    json_path: Optional[str] = None,
    html_path: Optional[str] = None,
    status: Optional[str] = None,
    targets: Optional[str] = None,
    params: Optional[str] = None,
) -> None:
    """Update run row (for async worker)."""
    conn = get_connection()
    try:
        updates = []
        args = []
        if state is not None:
            updates.append("state = ?")
            args.append(state)
        if started_at is not None:
            updates.append("started_at = ?")
            args.append(started_at)
        if finished_at is not None:
            updates.append("finished_at = ?")
            args.append(finished_at)
        if json_path is not None:
            updates.append("json_path = ?")
            args.append(json_path)
        if html_path is not None:
            updates.append("html_path = ?")
            args.append(html_path)
        if status is not None:
            updates.append("status = ?")
            args.append(status)
        if targets is not None:
            updates.append("targets = ?")
            args.append(targets)
        if params is not None:
            updates.append("params = ?")
            args.append(params)
        if not updates:
            return
        args.append(run_id)
        conn.execute(f"UPDATE runs SET {', '.join(updates)} WHERE id = ?", args)
        conn.commit()
    finally:
        conn.close()


def run_count_since(user_email: str, since_iso: str) -> int:
    """Number of runs started by this user at or after since_iso (for quota/throttle)."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM runs WHERE user_email = ? AND started_at >= ?",
            (user_email.strip().lower(), since_iso),
        ).fetchone()
        return int(row["n"]) if row else 0
    finally:
        conn.close()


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


# ---------------------------------------------------------------------------
# API keys (for CI / integrations)
# ---------------------------------------------------------------------------
def api_key_hash(plain_key: str) -> str:
    import hashlib
    return hashlib.sha256(plain_key.encode("utf-8")).hexdigest()


def api_key_create(user_email: str, key_hash: str, name: str) -> str:
    """Create an API key; returns the new key id."""
    user_email = user_email.strip().lower()
    key_id = str(uuid.uuid4())[:16]
    conn = get_connection()
    try:
        conn.execute(
            "INSERT INTO api_keys (id, user_email, key_hash, name) VALUES (?, ?, ?, ?)",
            (key_id, user_email, key_hash, (name or "CI key")[:128]),
        )
        conn.commit()
    finally:
        conn.close()
    return key_id


def api_key_get_email_by_hash(key_hash: str) -> Optional[str]:
    """Return user email if the key hash exists."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT user_email FROM api_keys WHERE key_hash = ?",
            (key_hash,),
        ).fetchone()
        return row["user_email"] if row else None
    finally:
        conn.close()


def api_key_list(user_email: str) -> List[Dict[str, Any]]:
    """List API keys for user (id, name, created_at; key_hash not returned)."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT id, name, created_at FROM api_keys WHERE user_email = ? ORDER BY created_at DESC",
            (user_email.strip().lower(),),
        ).fetchall()
        return [{"id": r["id"], "name": r["name"], "created_at": r["created_at"]} for r in rows]
    finally:
        conn.close()


def api_key_revoke(key_id: str, user_email: str) -> bool:
    """Revoke an API key if it belongs to the user. Returns True if deleted."""
    conn = get_connection()
    try:
        conn.execute(
            "DELETE FROM api_keys WHERE id = ? AND user_email = ?",
            (key_id, user_email.strip().lower()),
        )
        conn.commit()
        return conn.total_changes > 0
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Agent tokens (for private load agents; token bound to workspace)
# ---------------------------------------------------------------------------
def agent_token_hash(plain: str) -> str:
    import hashlib
    return hashlib.sha256(plain.encode("utf-8")).hexdigest()


def agent_token_create(workspace_id: str, user_email: str, name: str) -> tuple[str, str]:
    """Create agent token for workspace. Returns (token_id, plain_token). Plain token shown once only."""
    conn = get_connection()
    try:
        token_id = str(uuid.uuid4())[:16]
        plain = str(uuid.uuid4()) + str(uuid.uuid4())
        token_hash = agent_token_hash(plain)
        conn.execute(
            "INSERT INTO agent_tokens (id, workspace_id, user_email, token_hash, name) VALUES (?, ?, ?, ?, ?)",
            (token_id, workspace_id, user_email.strip().lower(), token_hash, (name or "Agent")[:128]),
        )
        conn.commit()
        return token_id, plain
    finally:
        conn.close()


def agent_token_get_by_hash(token_hash: str) -> Optional[Dict[str, Any]]:
    """Resolve token hash to agent token row (id, workspace_id, user_email)."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT id, workspace_id, user_email, name FROM agent_tokens WHERE token_hash = ?",
            (token_hash,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def agent_token_list(workspace_id: str, user_email: str) -> List[Dict[str, Any]]:
    """List agent tokens for workspace (id, name, created_at; no secret)."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT id, name, created_at FROM agent_tokens WHERE workspace_id = ? AND user_email = ? ORDER BY created_at DESC",
            (workspace_id, user_email.strip().lower()),
        ).fetchall()
        return [{"id": r["id"], "name": r["name"], "created_at": r["created_at"]} for r in rows]
    finally:
        conn.close()


def agent_token_revoke(token_id: str, user_email: str, workspace_id: str) -> bool:
    conn = get_connection()
    try:
        conn.execute(
            "DELETE FROM agent_tokens WHERE id = ? AND user_email = ? AND workspace_id = ?",
            (token_id, user_email.strip().lower(), workspace_id),
        )
        conn.commit()
        return conn.total_changes > 0
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Jobs (control plane dispatches; agent pulls and pushes results)
# ---------------------------------------------------------------------------
def job_insert(workspace_id: str, user_email: str, payload: str) -> str:
    """Enqueue job. state=queued. Returns job_id."""
    job_id = str(uuid.uuid4())[:16]
    conn = get_connection()
    try:
        conn.execute(
            """INSERT INTO jobs (id, workspace_id, user_email, payload, state)
               VALUES (?, ?, ?, ?, 'queued')""",
            (job_id, workspace_id, user_email.strip().lower(), payload),
        )
        conn.commit()
        return job_id
    finally:
        conn.close()


def job_get(job_id: str) -> Optional[Dict[str, Any]]:
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT id, workspace_id, user_email, payload, state, agent_id, run_id, created_at, updated_at, started_at, finished_at, error_message FROM jobs WHERE id = ?",
            (job_id,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def job_update(
    job_id: str,
    *,
    state: Optional[str] = None,
    agent_id: Optional[str] = None,
    run_id: Optional[str] = None,
    started_at: Optional[str] = None,
    finished_at: Optional[str] = None,
    error_message: Optional[str] = None,
) -> None:
    conn = get_connection()
    try:
        updates = ["updated_at = datetime('now')"]
        args: List[Any] = []
        if state is not None:
            updates.append("state = ?")
            args.append(state)
        if agent_id is not None:
            updates.append("agent_id = ?")
            args.append(agent_id)
        if run_id is not None:
            updates.append("run_id = ?")
            args.append(run_id)
        if started_at is not None:
            updates.append("started_at = ?")
            args.append(started_at)
        if finished_at is not None:
            updates.append("finished_at = ?")
            args.append(finished_at)
        if error_message is not None:
            updates.append("error_message = ?")
            args.append(error_message)
        if len(args) == 0:
            return
        args.append(job_id)
        conn.execute(f"UPDATE jobs SET {', '.join(updates)} WHERE id = ?", args)
        conn.commit()
    finally:
        conn.close()


def job_list(user_email: str, workspace_id: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
    conn = get_connection()
    try:
        if workspace_id:
            rows = conn.execute(
                """SELECT id, workspace_id, user_email, state, agent_id, run_id, created_at, updated_at, started_at, finished_at
                   FROM jobs WHERE user_email = ? AND workspace_id = ? ORDER BY created_at DESC LIMIT ?""",
                (user_email.strip().lower(), workspace_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """SELECT id, workspace_id, user_email, state, agent_id, run_id, created_at, updated_at, started_at, finished_at
                   FROM jobs WHERE user_email = ? ORDER BY created_at DESC LIMIT ?""",
                (user_email.strip().lower(), limit),
            ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def job_count_running_by_agent(agent_id: str) -> int:
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM jobs WHERE agent_id = ? AND state = 'running'",
            (agent_id,),
        ).fetchone()
        return int(row["n"]) if row else 0
    finally:
        conn.close()


def job_claim_next(workspace_id: str, agent_id: str, max_concurrent: int = 1) -> Optional[Dict[str, Any]]:
    """Claim next queued job for workspace. Returns job row or None. Sets state=running, agent_id, started_at."""
    conn = get_connection()
    try:
        if job_count_running_by_agent(agent_id) >= max_concurrent:
            return None
        row = conn.execute(
            """SELECT id, workspace_id, user_email, payload, state FROM jobs
               WHERE workspace_id = ? AND state = 'queued' ORDER BY created_at ASC LIMIT 1""",
            (workspace_id,),
        ).fetchone()
        if not row:
            return None
        job_id = row["id"]
        conn.execute(
            """UPDATE jobs SET state = 'running', agent_id = ?, started_at = datetime('now'), updated_at = datetime('now') WHERE id = ?""",
            (agent_id, job_id),
        )
        conn.commit()
        return dict(conn.execute(
            "SELECT id, workspace_id, user_email, payload, state, agent_id, run_id, created_at, updated_at, started_at, finished_at, error_message FROM jobs WHERE id = ?",
            (job_id,),
        ).fetchone())
    finally:
        conn.close()


def job_cancel_if_pending(job_id: str, user_email: str) -> bool:
    """Set state=canceled if job is queued or running and owned by user. Returns True if updated."""
    conn = get_connection()
    try:
        conn.execute(
            "UPDATE jobs SET state = 'canceled', updated_at = datetime('now') WHERE id = ? AND user_email = ? AND state IN ('queued', 'running')",
            (job_id, user_email.strip().lower()),
        )
        conn.commit()
        return conn.total_changes > 0
    finally:
        conn.close()
