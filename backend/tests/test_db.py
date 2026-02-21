"""Tests for SQLite persistence (backend.db)."""
import os
import tempfile
import pytest

@pytest.fixture(autouse=True)
def use_temp_db(monkeypatch):
    with tempfile.TemporaryDirectory() as d:
        db_path = os.path.join(d, "perfeto.db")
        import backend.db as db_module
        monkeypatch.setattr(db_module, "_db_path", lambda: db_path)
        yield


def test_user_create_and_get():
    from backend import db
    db.user_create("test@example.com", "hashed_password_here")
    user = db.user_get("test@example.com")
    assert user is not None
    assert user["email"] == "test@example.com"
    assert user["hashed_password"] == "hashed_password_here"
    assert db.user_get("other@example.com") is None


def test_workspace_ensure_default_and_list():
    from backend import db
    db.user_create("u@test.com", "hash")
    db.workspace_ensure_default("u@test.com", "default", "Default")
    items = db.workspace_list("u@test.com")
    assert len(items) >= 1
    assert any(w["id"] == "default" for w in items)


def test_workspace_user_has_access():
    from backend import db
    db.user_create("u2@test.com", "hash")
    db.workspace_ensure_default("u2@test.com", "default", "Default")
    assert db.workspace_user_has_access("u2@test.com", "default") is True
    assert db.workspace_user_has_access("u2@test.com", "other") is False


def test_run_insert_returns_id_and_run_get():
    from backend import db
    db.user_create("run@test.com", "hash")
    db.workspace_ensure_default("run@test.com", "default", "Default")
    rid = db.run_insert(
        "default", "run@test.com", "api",
        "2026-01-01T00:00:00", "2026-01-01T00:01:00",
        "/some/json.json", "/some/report.html", "passed",
        state="completed",
    )
    assert rid is not None
    assert len(rid) >= 1
    row = db.run_get(rid)
    assert row is not None
    assert row["id"] == rid
    assert row["user_email"] == "run@test.com"
    assert row.get("state") == "completed"
    db.run_update(rid, state="failed")
    row2 = db.run_get(rid)
    assert row2.get("state") == "failed"


def test_api_key_create_list_revoke():
    from backend import db
    db.user_create("key@test.com", "hash")
    key_hash = db.api_key_hash("perfeto_secret123")
    key_id = db.api_key_create("key@test.com", key_hash, "Test key")
    assert key_id is not None
    assert db.api_key_get_email_by_hash(key_hash) == "key@test.com"
    items = db.api_key_list("key@test.com")
    assert len(items) >= 1
    assert db.api_key_revoke(key_id, "key@test.com") is True
    assert db.api_key_get_email_by_hash(key_hash) is None
