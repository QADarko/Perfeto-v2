"""
Exploratory API test script. Run with backend server up:
  cd backend && uvicorn backend.app:app --reload
  python backend/tests/explore_api.py
Uses only stdlib (urllib, json) so no extra deps.
"""
import json
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "http://127.0.0.1:8000"
# Unique email so we always have a valid user (fresh or existing)
TEST_EMAIL = f"explore_{int(time.time())}@test.com"
TEST_PASSWORD = "Explore123!x"


def req(method, path, body=None, headers=None, form=None):
    url = BASE + path
    h = dict(headers or {})
    data = None
    if form:
        data = urllib.parse.urlencode(form).encode()
        h.setdefault("Content-Type", "application/x-www-form-urlencoded")
    elif body is not None:
        data = json.dumps(body).encode()
        h.setdefault("Content-Type", "application/json")
    r = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(r, timeout=15) as resp:
            return resp.getcode(), json.loads(resp.read().decode()) if resp.headers.get("Content-Type", "").startswith("application/json") else resp.read().decode()
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        try:
            body = json.loads(body)
        except Exception:
            pass
        return e.code, body
    except (ConnectionError, OSError) as e:
        return -1, {"detail": str(e), "_connection_error": True}


def main():
    errors = []
    # Health
    code, out = req("GET", "/api/health")
    assert code == 200, f"health {code}"
    print("GET /api/health OK")

    # Setup status
    code, out = req("GET", "/api/setup/status")
    assert code == 200 and "setup_complete" in out
    print("GET /api/setup/status OK")

    # Create admin (or register if setup already complete) with unique email
    code, out = req("POST", "/api/setup/create-admin", body={"email": TEST_EMAIL, "password": TEST_PASSWORD})
    if code in (200, 201):
        print("POST /api/setup/create-admin OK")
    elif code == 400 and isinstance(out, dict) and "already" in str(out.get("detail", "")).lower():
        code2, _ = req("POST", "/api/register", body={"email": TEST_EMAIL, "password": TEST_PASSWORD})
        if code2 not in (200, 201):
            errors.append(f"register {code2}")
        else:
            print("POST /api/register OK")
    else:
        errors.append(f"create-admin {code} {out}")

    # Login
    code, out = req("POST", "/api/login", form={"username": TEST_EMAIL, "password": TEST_PASSWORD})
    if code == -1 and isinstance(out, dict) and out.get("_connection_error"):
        errors.append(f"login: connection error (is server running on {BASE}?)")
        print("Login connection failed; stopping.")
        for e in errors:
            print("  ERROR:", e)
        return
    if code != 200:
        errors.append(f"login {code} {out}")
        print("Login failed; stopping.")
        for e in errors:
            print("  ERROR:", e)
        return
    token = out.get("access_token")
    assert token
    print("POST /api/login OK")

    auth = {"Authorization": f"Bearer {token}"}

    # Me
    code, out = req("GET", "/api/me", headers=auth)
    assert code == 200 and out.get("email") == TEST_EMAIL
    print("GET /api/me OK")

    # Workspaces
    code, out = req("GET", "/api/workspaces", headers=auth)
    assert code == 200 and isinstance(out, list)
    print("GET /api/workspaces OK")

    # API key create
    code, out = req("POST", "/api/me/keys", body={"name": "Explore"}, headers=auth)
    if code != 200:
        errors.append(f"create key {code} {out}")
    else:
        assert "key" in out and out["key"].startswith("perfeto_")
        key_id = out["id"]
        print("POST /api/me/keys OK")
        # Auth with API key
        code2, out2 = req("GET", "/api/me", headers={"Authorization": f"Bearer {out['key']}"})
        if code2 != 200:
            errors.append(f"me with api key {code2} {out2}")
        else:
            print("GET /api/me with API key OK")
        # Revoke
        code3, _ = req("DELETE", f"/api/me/keys/{key_id}", headers=auth)
        assert code3 == 200
        print("DELETE /api/me/keys OK")

    # Run status 404
    code, out = req("GET", "/api/runs/nonexistent-123", headers=auth)
    assert code == 404
    print("GET /api/runs/{id} 404 OK")

    # Single run (minimal; may hit network)
    code, out = req("POST", "/api/run", body={
        "scope": "single",
        "url": "https://httpbin.org/get",
        "workspace_id": "default",
        "mode": "api",
        "timeout": 10,
    }, headers=auth)
    if code != 200:
        errors.append(f"run single {code} {out}")
    else:
        run_id = out.get("run_id")
        if run_id:
            code2, out2 = req("GET", f"/api/runs/{run_id}", headers=auth)
            if code2 != 200:
                errors.append(f"get run status {code2} {out2}")
            else:
                assert out2.get("state") == "completed"
                print("POST /api/run (single) + GET /api/runs/{id} OK")
        else:
            errors.append("run_id missing in RunResponse")

    # Reports list
    code, out = req("GET", "/api/reports", headers=auth)
    assert code == 200 and isinstance(out, list)
    print("GET /api/reports OK")

    # Collections (empty is ok)
    code, out = req("GET", "/api/collections", headers=auth)
    assert code == 200 and isinstance(out, list)
    print("GET /api/collections OK")

    if errors:
        print("\nErrors:")
        for e in errors:
            print(" ", e)
    else:
        print("\nAll exploratory checks passed.")


if __name__ == "__main__":
    main()
