"""Collections built from requests of other collections (smoke, regression, ...)."""
import json

import pytest

from backend.tests.test_app import auth_headers, client, use_temp_db  # noqa: F401
from backend.tests.test_run_types import api, run  # noqa: F401


def _item(name, url, method="GET"):
    return {"name": name, "request": {"method": method, "url": url, "header": [{"key": "X-Key", "value": "{{key}}"}]}}


@pytest.fixture
def calls(run, api, client, auth_headers, monkeypatch, tmp_path):  # noqa: F811
    import backend.app as app_module

    monkeypatch.setattr(app_module.workspaces, "get_collection_file", lambda *a: str(tmp_path / "collection.json"))
    monkeypatch.setattr(app_module.workspaces, "get_env_file", lambda *a: str(tmp_path / "env.json"))

    def call(method, path, expect=200, **kwargs):
        r = client.request(method, path, headers=auth_headers, **kwargs)
        assert r.status_code == expect, r.text
        return r.json()

    def load_postman():
        coll = {"item": [
            {"name": "Assets", "item": [_item("List", f"{api.url}/items?id=1"), {"name": "Admin", "item": [_item("Get", f"{api.url}/items?id=2")]}]},
            {"name": "Users", "item": [_item("List", f"{api.url}/items?id=3")]},
        ]}
        return call("POST", "/api/import-postman", files={"file": ("c.json", json.dumps(coll), "application/json")})

    call.load_postman = load_postman
    call.groups = lambda: {c["name"]: [r["name_path"] for r in c["requests"]] for c in call("GET", "/api/collections")}
    load_postman()
    return call


BUILD = "/api/collections/groups"


def test_build_run_and_extend_a_collection(calls, run, api):  # noqa: F811
    made = calls("POST", BUILD, json={"name": "Smoke", "name_paths": ["Assets/List", "Users/List"]})
    assert made == {"name": "Smoke", "added": 2, "skipped": 0}
    assert calls.groups()["Smoke"] == ["Smoke/Assets/List", "Smoke/Users/List"]
    assert len(calls.groups()["Assets"]) == 2  # originals stay
    copied = calls("GET", "/api/collections/request", params={"name_path": "Smoke/Users/List"})
    assert copied["url"].endswith("id=3") and copied["headers"] == {"X-Key": "{{key}}"}

    more = calls("POST", BUILD, json={"name": "Smoke", "name_paths": ["Assets/List", "Assets/Admin/Get"], "add_to_existing": True})
    assert (more["added"], more["skipped"]) == (1, 1)

    api.seen.clear()
    result = run(scope="collection", mode="api", collection_name="Smoke")["payload"]
    assert [r["name_path"] for r in result["results"]] == ["Smoke/Assets/List", "Smoke/Users/List", "Smoke/Assets/Admin/Get"]
    assert len(api.seen) == 3


def test_copy_of_a_copy_keeps_the_original_path(calls):
    calls("POST", BUILD, json={"name": "Smoke", "name_paths": ["Assets/List"]})
    made = calls("POST", BUILD, json={"name": "Regression", "name_paths": ["Assets/List", "Smoke/Assets/List", "Users/List"]})
    assert made["added"] == 2
    assert calls.groups()["Regression"] == ["Regression/Assets/List", "Regression/Users/List"]


def test_running_all_collections_does_not_repeat_copies(calls, run, api):  # noqa: F811
    calls("POST", BUILD, json={"name": "Smoke", "name_paths": ["Assets/List", "Users/List"]})
    api.seen.clear()
    run(scope="collection", mode="api")
    assert len(api.seen) == 3
    calls("DELETE", f"{BUILD}/Assets")  # its copy is now the only one left
    api.seen.clear()
    run(scope="collection", mode="api")
    assert sorted(p[-1] for _, p, _ in api.seen) == ["1", "3"]


def test_import_keeps_built_collections(calls):
    calls("POST", BUILD, json={"name": "Smoke", "name_paths": ["Assets/List"]})
    calls("PATCH", f"{BUILD}/Smoke", json={"name": "Nightly"})
    calls.load_postman()
    assert calls.groups()["Nightly"] == ["Nightly/Assets/List"]
    assert sorted(calls.groups()) == ["Assets", "Nightly", "Users"]
    calls("DELETE", f"{BUILD}/Nightly")
    calls.load_postman()
    assert sorted(calls.groups()) == ["Assets", "Users"]


@pytest.mark.parametrize("body,status", [
    ({"name": "assets", "name_paths": ["Users/List"]}, 409),
    ({"name": "a/b", "name_paths": ["Users/List"]}, 400),
    ({"name": "  ", "name_paths": ["Users/List"]}, 400),
    ({"name": "Smoke", "name_paths": ["Users/Gone"]}, 400),
    ({"name": "Smoke", "name_paths": []}, 422),
    ({"name": "Smoke", "name_paths": ["Users/List"], "add_to_existing": True}, 404),
])
def test_invalid_input_changes_nothing(calls, body, status):
    before = calls.groups()
    calls("POST", BUILD, expect=status, json=body)
    assert calls.groups() == before
