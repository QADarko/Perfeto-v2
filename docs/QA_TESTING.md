# Perfeto v2 – QA Testing Guide

Principal QA and Web Dev checklist: functional, scalability, UI/UX, cross-browser, report charts, and text consistency.

---

## 1. Functional testing

### Auth & workspace
- [ ] **Register** – New user can register; validation for email/password (min 8 chars).
- [ ] **Login / Logout** – Login with valid credentials; logout clears session/cookie.
- [ ] **Protected routes** – Unauthenticated users are redirected to login.
- [ ] **Workspaces** – List, create; default workspace exists; workspace switch persists.

### Collections
- [ ] **Import Postman** – Upload collection JSON; requests appear grouped by collection name.
- [ ] **CRUD requests** – Create, edit, delete requests; name_path and URL validation.
- [ ] **Rename / delete group** – Group rename updates all name_paths; delete removes all requests in group.

### Run & reports
- [ ] **Single request** – Run one URL (GET etc.); result shows status, elapsed, headers, body preview.
- [ ] **API (functional) run** – Run collection in API mode; passed/failed counts and results table.
- [ ] **Load run** – VUs, duration; samples, RPS, P95, failed; by_request table.
- [ ] **Security run** – Findings table; HTTPS and missing headers.
- [ ] **Combined modes** – api+load, api+security, suite; all sub-reports and status (passed/failed/warning).
- [ ] **Report list** – Reports sorted newest first; type, collection, started/finished, status.
- [ ] **Report detail** – Select report loads correct block (functional/load/security/single/suite).
- [ ] **Export JSON / Print** – Export JSON downloads; Print opens print dialog for PDF save.

### Backend API
- [ ] **Caps** – `PERFETO_MAX_VUS`, `PERFETO_MAX_DURATION`, `PERFETO_MAX_TIMEOUT` enforced.
- [ ] **Path safety** – Invalid report_id and group/name_path rejected (no path traversal).
- [ ] **Health** – `GET /api/health` returns 200.

---

## 2. Report pie charts & charts behavior

### Pie chart (passed/failed)
- [ ] **Functional report** – Pie shows passed vs failed; 100% passed = green; 100% failed = red; mixed = two segments.
- [ ] **Load report** – Pie uses **samples − failed** (passed) vs **failed**, not `ok`.
- [ ] **Security report** – Pie = compliant vs non-compliant; when **no findings** (0 endpoints), show “No endpoints scanned” and no pie.
- [ ] **Suite report** – Pie aggregates API + load passed/failed.
- [ ] **Edge cases:**
  - [ ] 0 passed, 0 failed → backend/frontend show 0% (no crash).
  - [ ] Negative or NaN values → clamped to 0; no broken layout.
  - [ ] Very large numbers → pie still renders (backend: svg_pie; frontend: PieChart).

### Bar chart
- [ ] **Functional** – Bar = response time by request (elapsed_ms); labels from name_path.
- [ ] **Load** – Bar = P95 (or avg) by request.
- [ ] **Security** – Bar = security score by endpoint.
- [ ] **Empty / zero values** – No crash; empty state or zero-width bars where appropriate.
- [ ] **Negative values** – Clamped to 0 for width calculation.

### Exported HTML report
- [ ] **Charts section** – “Charts” section contains non-empty pie (and bar when data exists) for functional, load, security, suite.
- [ ] **Single run** – No pie/bar required; rest of report correct.

---

## 3. UI/UX

### Layout & navigation
- [ ] **Header** – Logo, nav (Dashboard, Collections, Run, Reports), user menu (Account, Logout).
- [ ] **Responsive** – Usable on narrow viewports; tables/cards stack or scroll.
- [ ] **Loading states** – “Loading report…”, run in progress; no flash of wrong content.

### Forms & actions
- [ ] **Buttons** – Primary/secondary/outline; disabled when appropriate.
- [ ] **Run config** – Scope (single/collection), mode, URL/method (single), collection (collection), timeout, VUs, duration; validation messages clear.
- [ ] **Tables** – Sort/scroll where applicable; headers and cells readable.

### Reports UX
- [ ] **KPI cards** – Values and labels aligned; “—” for missing values.
- [ ] **Quality Gate** – Shows PASSED/FAILED/warning; “—” when no score.
- [ ] **Print/PDF** – Print view hides no-print elements (e.g. export buttons).

---

## 4. Cross-browser & compatibility

- [ ] **Chrome/Edge** – Full flow: login, run, reports, charts, export.
- [ ] **Firefox** – Same as above; SVG and CSS variables supported.
- [ ] **Safari** – Same; check SVG and flex/grid.
- [ ] **Mobile viewport** – Layout and touch targets acceptable.

---

## 5. Text & typography consistency

### Design tokens (theme.css)
- **Headings:** `--font-size-h1` (22px), `--font-size-h2` (18px).
- **Body:** `--font-size-body` (14px), `--font-size-small` (12px), `--font-size-tiny` (11px).
- **Font family:** `--font-sans` (Plus Jakarta Sans, system-ui, …).

### Checklist
- [ ] **Headings** – Section titles use `section-title`, `report-section-title`, `report-details-title` or equivalent; no random font sizes.
- [ ] **Body/captions** – Muted text uses `var(--color-text-muted)` and `var(--font-size-small)` or `var(--font-size-tiny)`.
- [ ] **Labels** – KPI labels, table headers, form labels use small/tiny and muted where defined.
- [ ] **Monospace** – Code/URLs/headers use `ui-monospace, monospace` or `var(--font-mono)`.
- [ ] **No inline magic numbers** – Prefer `var(--font-size-small)` over raw `12` or `11` for consistency.
- [ ] **Report HTML** – Standalone report uses its own CSS (e.g. `.k`, `.v`, `.card`); font-size and weights consistent in that file.

---

## 6. Scalability & performance

- [ ] **Large collection** – Import and list 100+ requests; UI remains responsive.
- [ ] **Many reports** – List 50+ reports; sorting and selection work.
- [ ] **Long run** – Load run with max VUs/duration; no timeout or UI freeze; report loads.
- [ ] **Large response body** – Single run with big body_preview; preview capped, no hang.

---

## 7. Automated tests (current)

- **Backend (pytest):** `backend/tests/test_perfeto.py`
  - Perfeto constants, SSRF, jsonpath, assertions, security posture.
  - **Reporting:** `svg_pie` (all passed, all failed, mixed, 0/0, negative, large numbers).
  - **generate_report:** functional, load, security, suite reports contain “Charts” and chart-box/svg content.
- **Frontend:** Add component tests for `PieChart` / `BarChart` with 0/0, negative, and NaN props if using Jest/RTL.

---

## 8. Quick regression checklist (before release)

1. Login → Dashboard → Collections (import if needed) → Run (single + API) → Reports → open report → Export JSON, Print.
2. Run load + security; open suite report; confirm all three blocks and pie/bar.
3. Security report with 0 findings shows “No endpoints scanned” and no pie.
4. One pass over typography: headings and body use CSS variables; no obvious font-size outliers.
