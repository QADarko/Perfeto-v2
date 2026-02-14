# Perfeto UI – Regression Checklist (Senior QA)

## Pre-requisites
- Backend: `npm run dev:backend` (or `uvicorn backend.app:app --reload --port 8000`)
- Frontend: `npm run dev`
- Default admin: **admin@perfeto.local** / **Admin123!**

---

## 1. Authentication

| # | Test | Steps | Expected |
|---|------|--------|----------|
| 1.1 | Unauthenticated redirect | Open `http://localhost:5173/` or `/dashboard` | Redirect to `/login` |
| 1.2 | Login with default admin | Email: `admin@perfeto.local`, Password: `Admin123!` → Continue | Redirect to `/dashboard` |
| 1.3 | Login with invalid credentials | Wrong email/password → Continue | Error message shown, stay on login |
| 1.4 | Login validation | Empty email or password | Browser validation or error |
| 1.5 | Register new user | Go to Register → email `user@test.com`, password `Test1234!` → Register | Redirect to `/login`, no form block |
| 1.6 | Register validation | Password without number or &lt; 8 chars | Clear error message (e.g. "Password must contain letters and numbers") |
| 1.7 | Register duplicate email | Register same email twice | "Email already registered" |
| 1.8 | Logout | Dashboard → Sign out | Redirect to `/login`, token cleared |
| 1.9 | Expired/invalid token | Use app, then clear localStorage or wait for token expiry, then trigger any API call | Redirect to `/login` (401 handling) |

---

## 2. Dashboard

| # | Test | Steps | Expected |
|---|------|--------|----------|
| 2.1 | Load | Login → Dashboard | KPIs and "Collections in this workspace" visible |
| 2.2 | Empty collections | No collection imported | Message: "No collections yet. Click Import in the sidebar..." |
| 2.3 | With collections | After importing a collection | Collection names and request counts listed |
| 2.4 | Recent runs | View "Recent runs" table | Mock or real data, no crash |

---

## 3. Collections (sidebar + tab)

| # | Test | Steps | Expected |
|---|------|--------|----------|
| 3.1 | Sidebar collections | Login with no collection | "No collections" or empty list |
| 3.2 | Import Postman | Sidebar → Import → select .json | Collections refresh, new requests in sidebar |
| 3.3 | Search collections | Type in "Search collections" | List filters by name |
| 3.4 | Expand/collapse | Click collection name | Requests expand/collapse with method badges |
| 3.5 | Click request in sidebar | Click a request | Navigate to Run with URL/method prefilled (single scope) |
| 3.6 | Collections tab | Go to Collections | Table of requests or empty state; Quick run navigates to Run |

---

## 4. Run

| # | Test | Steps | Expected |
|---|------|--------|----------|
| 4.1 | Single request | Scope: Single request, URL + Method GET → Run | API called, response panel shows status and payload |
| 4.2 | Single POST | Method POST, URL e.g. https://httpbin.org/post | Run completes, response shown |
| 4.3 | Collection run (no collection) | Scope: Collection, Run | Error or "no collection" message |
| 4.4 | Collection run (with collection) | Import collection first, Scope: Collection, Mode: API → Run | Run completes, response with ui_status and payload |
| 4.5 | Run failure (invalid URL / 4xx) | Single request with bad URL or 404 | Error message, no crash, running state resets |
| 4.6 | 401 on run | Expire token, then Run | Redirect to login |

---

## 5. Reports

| # | Test | Steps | Expected |
|---|------|--------|----------|
| 5.1 | List reports | Login → Reports | Table of reports or empty; filter by type works |
| 5.2 | Select report | Click a row | Selected report summary and details load |
| 5.3 | Functional report | Select API/functional report | KPIs, duration formatted, pie chart, details table |
| 5.4 | Load report | Select load report | KPIs, pie, "Details by request" table |
| 5.5 | Security report | Select security report | KPIs, security findings table |
| 5.6 | Suite report | Select suite report | API + Load + Security sections and tables |
| 5.7 | Export JSON | Select report → Export JSON | File downloads |
| 5.8 | Print / PDF | Select report → Print / Save as PDF | Print dialog; only report content (no nav/sidebar) |
| 5.9 | 401 on reports | Expire token, open Reports or select report | Redirect to login |

---

## 6. UI / UX

| # | Test | Steps | Expected |
|---|------|--------|----------|
| 6.1 | KPI value overflow | Reports with long duration text | Text contained in card, no overflow (ellipsis/word-break) |
| 6.2 | Theme toggle | Header → Dark/Light | Theme switches |
| 6.3 | Nav tabs | Dashboard, Collections, Run, Reports | Active state, correct content |
| 6.4 | Responsive / print | Print preview | Header, nav, sidebar hidden in print |

---

## 7. Backend

| # | Test | Steps | Expected |
|---|------|--------|----------|
| 7.1 | Health | `GET http://localhost:8000/api/health` | `{"status":"ok"}` |
| 7.2 | Protected without token | `GET http://localhost:8000/api/collections` no Authorization | 401 |
| 7.3 | Admin seed | Fresh install, no `.perfeto/users.json` | File created with admin user on first request or startup |

---

## Sign-off

- [ ] All critical paths (login, register, logout, run, reports, export) executed
- [ ] No console errors or unhandled rejections on happy path
- [ ] 401 redirects to login and clears token
- [ ] Register form does not block; error messages displayed for validation
