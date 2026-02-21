# CI/CD examples for Perfeto

Copy-paste ready templates to run Perfeto API tests in your pipeline. Use **POST /api/run** to execute collections and fail the job when the run fails.

## Prerequisites

- **Perfeto API** running and reachable from the CI runner (e.g. `https://api.perfeto.example.com` or your self-hosted URL).
- **Auth:** Use an access token (from login response or, when available, API key). Set:
  - `PERFETO_API_URL` — base URL of the API (e.g. `http://localhost:8000` or `https://api.perfeto.example.com`).
  - `PERFETO_AUTH_TOKEN` — Bearer token (store as CI secret).

## General flow

1. Trigger run: `POST {{PERFETO_API_URL}}/api/run` with body: `{ "scope": "collection", "mode": "api", "workspace_id": "...", "collection_name": "My Collection" }`.
2. Parse response: `ui_status` is `"passed"` | `"failed"` | `"warning"`.
3. Fail the job if `ui_status === "failed"` (and optionally on `"warning"`).

For **load** or **security** or **combined** runs, set `mode` to `"load"`, `"security"`, `"api+load+security"`, etc., and include `vus` / `duration` when needed.

## Files

| File | Use case |
|------|----------|
| `github-actions.example.yml` | GitHub Actions workflow. |
| `gitlab-ci.example.yml` | GitLab CI pipeline. |
| `azure-pipelines.example.yml` | Azure DevOps pipeline. |

Copy the example into your repo and adjust `PERFETO_API_URL`, `PERFETO_AUTH_TOKEN` (as secret), `workspace_id`, and `collection_name` to match your setup.
