# Perfeto – App purpose and implementation status

## Purpose

Perfeto is an app to **run API test automation as collections** and to support **load** and **security** testing, with **performance metrics** in mind.

- **Primary**: Run automated API tests as **collections** (e.g. regression, smoke).
- **Secondary**: **Load testing** and **security checks** on the same or selected requests.
- **Manual testing**: Option to **execute single APIs manually** for ad‑hoc checks.
- **Navigation**: **Workspace** selector in the nav; **sidebar** shows **Collections** (e.g. Regression, Smoke). Manual run is available from the Run screen.

---

## Implemented

### Navigation and layout

- **Workspace dropdown** in the header: shows current workspace (e.g. “Default workspace”), click to open list. Ready for multiple workspaces later; currently one workspace.
- **Nav tabs**: Dashboard, Collections, Run, Reports.
- **Sidebar**: Label **“Collections”**; lists collections (from Postman import – each top-level folder becomes a collection, e.g. Regression, Smoke). New / Import, search, expand/collapse, method badges. Clicking a request opens **Run** in **Manual API test** mode with URL and method prefilled.

### Collections and automation

- **Import Postman** collection (sidebar or Collections page); stored in `.perfeto/collection.json`. Grouped by first path segment (folder name) → collections like “Regression”, “Smoke”.
- **Run collection**: Run screen → Scope **“Collection (automation)”** → run full collection in API / Load / Security / or combined modes. Reports saved and listed under Reports.

### Manual API testing

- **Run** → Scope **“Manual API test”** → set Method (GET/POST/PUT/PATCH/DELETE) and URL → Run. Single-request execution with response panel.
- **From sidebar**: Click any request in a collection → navigates to Run with **Manual API test** and URL/method prefilled.

### Load testing

- Run collection in Load (or combined) mode; VUs, duration, timeout.
- **Reports**: RPS, Error %, P50/P95/P99, samples, failed, duration; pie chart; bar chart (P95 by request); table with P50/P95 per request.

### Security testing

- Run collection in Security (or combined) mode; checks HTTPS and security headers.
- **Reports**: Endpoints, HTTPS OK, compliant count, compliance %, weak/missing; pie + bar chart; table with score and per-header ✅/❌ (strict-transport-security, content-security-policy, x-frame-options, etc.).

### API (functional) reports and performance

- **Reports**: Total / Passed / Failed, Duration, **Avg ms**, **P95 ms**, **P99 ms**; pie chart; bar chart (response time by request); table with optional Assertions column.
- Backend stores `avg_ms`, `p95_ms`, `p99_ms` on functional runs.

### Suite / combination reports

- Suite reports show **full** API, Load, and Security sections (same KPIs, charts, and tables as individual report types).

### Auth and backend

- Login / Register; default admin; JWT; protected API.
- Backend: collections, run (single + collection), reports, import Postman.

---

## To add (gaps)

| Area | What’s missing |
|------|----------------|
| **Workspaces** | Backend and UI for **multiple workspaces** (e.g. per project): list, create, switch, and scope collections/reports per workspace. Right now one global collection file. |
| **Collections** | Create/rename/delete collections in the UI (not only via Postman import). Optional: multiple collections per workspace with explicit names (Regression, Smoke, etc.) instead of only deriving from folder names. |
| **Environments** | Environment selector (PROD/STAGE) is visible but not wired: no env switching or per-env variables in the backend. |
| **Dashboard** | KPIs are placeholders (e.g. “Total runs 128”). Connect to real report history and show last run status, recent runs, and links to Reports. |
| **Performance** | More performance metrics (e.g. trend over time, baselines, thresholds) and optional alerts. Currently: latency percentiles and RPS in reports. |

---

## Quick reference

- **Run automation**: Run → **Collection (automation)** → choose mode (API / Load / Security / combos) → Run.
- **Manual API test**: Run → **Manual API test** → Method + URL → Run, or click a request in the sidebar.
- **Collections** in the sidebar = folders from your Postman collection (name them e.g. Regression, Smoke when importing).
- **Workspace** = current context; dropdown in the header (multi-workspace to be added).
