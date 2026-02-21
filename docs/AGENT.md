# Perfeto Private Load Agent

The agent runs **inside your network** and executes load/API tests that can reach internal endpoints. The control plane (API) never needs direct access to your services.

## Architecture

- **Control plane (API):** Dispatches jobs (run requests), stores results, serves UI and reports.
- **Agent:** Polls for jobs, fetches collection + env from the API, runs tests locally, pushes results back.
- **Job states:** `queued` → `running` → `completed` | `failed` | `canceled`.

## 1. Create an agent token (control plane)

In the UI or via API, create an agent token for a workspace:

- **API:** `POST /api/workspaces/{workspace_id}/agent-tokens` with optional `{"name": "K8s agent"}`.
- Response includes `token` **once**; store it securely (e.g. Kubernetes Secret).

The token is bound to that workspace and its collection/env.

## 2. Run the agent

Set the token and control plane URL, then start the agent.

**Environment variables:**

| Variable | Description | Default |
|----------|-------------|---------|
| `PERFETO_AGENT_TOKEN` | Agent token (required) | — |
| `PERFETO_CONTROL_PLANE_URL` | API base URL | `http://localhost:8000` |
| `PERFETO_AGENT_POLL_INTERVAL` | Seconds between claim attempts when no job | `10` |
| `PERFETO_AGENT_MAX_CONCURRENT` | Max concurrent jobs per agent | `1` |

**From project root:**

```bash
export PERFETO_AGENT_TOKEN="<token-from-step-1>"
export PERFETO_CONTROL_PLANE_URL="https://perfeto.example.com"
python agent/run_agent.py
```

## 3. Docker

Build and run:

```bash
# From repo root
docker build -f agent/Dockerfile -t perfeto-agent .
docker run --rm -e PERFETO_AGENT_TOKEN="<token>" -e PERFETO_CONTROL_PLANE_URL="https://perfeto.example.com" perfeto-agent
```

## 4. Kubernetes

Example deployment (token from Secret):

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: perfeto-agent
spec:
  replicas: 1
  selector:
    matchLabels:
      app: perfeto-agent
  template:
    metadata:
      labels:
        app: perfeto-agent
    spec:
      containers:
        - name: agent
          image: perfeto-agent:latest
          env:
            - name: PERFETO_AGENT_TOKEN
              valueFrom:
                secretKeyRef:
                  name: perfeto-agent-token
                  key: token
            - name: PERFETO_CONTROL_PLANE_URL
              value: "https://perfeto.example.com"
            - name: PERFETO_AGENT_MAX_CONCURRENT
              value: "2"
```

Create the secret:

```bash
kubectl create secret generic perfeto-agent-token --from-literal=token='<your-agent-token>'
```

## 5. Queue a job (control plane)

- **UI:** Use “Run” with “Execute on agent” (or equivalent) so the run is enqueued instead of run inline.
- **API:** `POST /api/jobs` with the same body as `POST /api/run` (RunRequest). Response: `{ "job_id": "...", "state": "queued" }`.

Jobs are processed by any agent that has a token for that workspace. Concurrency is limited per agent via `PERFETO_AGENT_MAX_CONCURRENT`.

## 6. Results

When the agent finishes a job, it POSTs the result to the control plane. The API stores the report and run metadata as usual; reports appear in the same reports list and can be viewed in the UI.

## Security

- The agent uses the token only to claim jobs and fetch workspace files (collection + env). It never receives or stores user passwords.
- All traffic to the control plane should use HTTPS in production.
- Revoke tokens from the workspace settings (or `DELETE /api/workspaces/{workspace_id}/agent-tokens/{token_id}`) when an agent is decommissioned.
