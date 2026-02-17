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
