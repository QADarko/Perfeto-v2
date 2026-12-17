"""API tests for backend app: auth, API keys, run status, domain allowlist."""
import os
import tempfile
import pytest

try:
    from fastapi.testclient import TestClient
except RuntimeError:
    TestClient = None  # httpx not installed


pytestmark = pytest.mark.skipif(TestClient is None, reason="httpx required for TestClient")

@pytest.fixture(autouse=True)
def use_temp_db(monkeypatch):
    with tempfile.TemporaryDirectory() as d:
        db_path = os.path.join(d, "perfeto.db")
        import backend.db as db_module
        monkeypatch.setattr(db_module, "_db_path", lambda: db_path)
        import backend.auth as auth_module
        monkeypatch.setattr(auth_module, "_rate", {})  # login rate limit is shared across tests
        yield


@pytest.fixture
def client():
    from backend.app import app
    return TestClient(app, raise_server_exceptions=True)


@pytest.fixture
def auth_headers(client):
    """Create first admin, login, return Authorization header."""
    r = client.post("/api/setup/create-admin", json={"email": "admin@test.com", "password": "Admin123!x"})
    assert r.status_code in (200, 201)
    r = client.post("/api/login", data={"username": "admin@test.com", "password": "Admin123!x"})
    assert r.status_code == 200
    data = r.json()
    token = data.get("access_token")
    assert token
    return {"Authorization": f"Bearer {token}"}


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert "ok" in r.json() or "status" in r.json()


def test_setup_status_incomplete(client):
    r = client.get("/api/setup/status")
    assert r.status_code == 200
    assert r.json().get("setup_complete") is False


def test_create_admin_then_login(client):
    r = client.post("/api/setup/create-admin", json={"email": "a@b.com", "password": "Pass1234!x"})
    assert r.status_code in (200, 201)
    r = client.post("/api/login", data={"username": "a@b.com", "password": "Pass1234!x"})
    assert r.status_code == 200
    assert "access_token" in r.json()


def test_me_requires_auth(client):
    r = client.get("/api/me")
    assert r.status_code == 401


def test_me_returns_email(client, auth_headers):
    r = client.get("/api/me", headers=auth_headers)
    assert r.status_code == 200
    assert r.json().get("email") == "admin@test.com"


def test_api_key_create_list_revoke(client, auth_headers):
    r = client.post("/api/me/keys", json={"name": "Test key"}, headers=auth_headers)
    assert r.status_code == 200
    data = r.json()
    assert "id" in data and "key" in data and data["key"].startswith("perfeto_")
    key_id = data["id"]
    plain_key = data["key"]

    r = client.get("/api/me/keys", headers=auth_headers)
    assert r.status_code == 200
    items = r.json()
    assert isinstance(items, list)
    assert any(k["id"] == key_id for k in items)

    # Auth with API key
    r = client.get("/api/me", headers={"Authorization": f"Bearer {plain_key}"})
    assert r.status_code == 200
    assert r.json().get("email") == "admin@test.com"

    r = client.delete(f"/api/me/keys/{key_id}", headers=auth_headers)
    assert r.status_code == 200
    r = client.get("/api/me/keys", headers=auth_headers)
    assert not any(k["id"] == key_id for k in r.json())


def test_run_status_404_without_auth(client):
    r = client.get("/api/runs/nonexistent-id")
    assert r.status_code == 401


def test_run_status_404_not_found(client, auth_headers):
    r = client.get("/api/runs/nonexistent-id-12345", headers=auth_headers)
    assert r.status_code == 404


def test_run_status_returns_run_after_single_run(client, auth_headers):
    client.get("/api/workspaces", headers=auth_headers)
    r = client.post(
        "/api/run",
        json={
            "scope": "single",
            "url": "https://httpbin.org/get",
            "workspace_id": "default",
            "mode": "api",
            "timeout": 10,
        },
        headers=auth_headers,
    )
    assert r.status_code == 200
    payload = r.json()
    run_id = payload.get("run_id")
    assert run_id, "RunResponse should include run_id"
    r2 = client.get(f"/api/runs/{run_id}", headers=auth_headers)
    assert r2.status_code == 200
    assert r2.json().get("state") == "completed"
    assert r2.json().get("id") == run_id


def test_domain_allowlist_blocks_disallowed_host(client, auth_headers, monkeypatch):
    monkeypatch.setenv("PERFETO_ALLOWED_LOAD_DOMAINS", "allowed.example.com")
    # Reset module-level cache so env is re-read
    import backend.app as app_module
    app_module._ALLOWED_LOAD_DOMAINS = None
    r = client.post(
        "/api/run",
        json={
            "scope": "single",
            "url": "https://disallowed.example.com/foo",
            "workspace_id": "default",
            "mode": "api",
            "timeout": 5,
        },
        headers=auth_headers,
    )
    assert r.status_code == 400
    assert "allowed" in r.json().get("detail", "").lower() or "restricted" in r.json().get("detail", "").lower()


def test_domain_allowlist_allows_listed_host(client, auth_headers, monkeypatch):
    monkeypatch.setenv("PERFETO_ALLOWED_LOAD_DOMAINS", "httpbin.org")
    import backend.app as app_module
    app_module._ALLOWED_LOAD_DOMAINS = None
    client.get("/api/workspaces", headers=auth_headers)
    r = client.post(
        "/api/run",
        json={
            "scope": "single",
            "url": "https://httpbin.org/get",
            "workspace_id": "default",
            "mode": "api",
            "timeout": 10,
        },
        headers=auth_headers,
    )
    assert r.status_code == 200


def test_domain_allowlist_unset_allows_all_on_repeat_calls(monkeypatch):
    monkeypatch.delenv("PERFETO_ALLOWED_LOAD_DOMAINS", raising=False)
    import backend.app as app_module
    monkeypatch.setattr(app_module, "_ALLOWED_LOAD_DOMAINS", None)
    for _ in range(2):
        app_module._validate_load_domains(["https://any.example.org/x"])


def test_single_run_forwards_headers_and_body(client, auth_headers, monkeypatch):
    """POST /api/run with scope=single sends the given body and headers to the target."""
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    monkeypatch.delenv("PERFETO_ALLOWED_LOAD_DOMAINS", raising=False)
    import backend.app as app_module
    monkeypatch.setattr(app_module, "_ALLOWED_LOAD_DOMAINS", None)
    received = {}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            received["content_type"] = self.headers.get("Content-Type")
            received["body"] = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode("utf-8")
            self.send_response(201)
            self.end_headers()
            self.wfile.write(b"x" * 50_000)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        r = client.post(
            "/api/run",
            json={
                "scope": "single",
                "url": f"http://127.0.0.1:{server.server_port}/items",
                "method": "POST",
                "headers": {"Content-Type": "application/json"},
                "body": '{"name": "Žan"}',
            },
            headers=auth_headers,
        )
    finally:
        server.shutdown()
        server.server_close()
    assert r.status_code == 200
    assert r.json()["payload"]["status"] == 201
    assert len(r.json()["payload"]["body_preview"]) == 50_000
    assert received == {"content_type": "application/json", "body": '{"name": "Žan"}'}
