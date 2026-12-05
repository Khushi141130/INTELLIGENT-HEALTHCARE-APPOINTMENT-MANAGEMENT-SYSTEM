# End-to-end tests (Playwright)

Browser and API tests covering all three roles (56 tests in 8 spec files). The suite starts **its own** API (port 8100,
throwaway database in `e2e/.tmp/`) and web server (port 5180), so it never touches the demo
database and can run while the demo is open.

```bash
cd e2e
npm install                      # once
npx playwright install chromium  # once
npm test                         # headless, about 1.5 min
npm run test:headed              # watch it drive the browser
npm run report                   # open the HTML report (traces and videos on failure)
```

Requires the backend venv (`backend/.venv`) and `frontend/node_modules` to be installed.

| File | Covers |
|---|---|
| `01-auth` | login, wrong password, demo shortcuts, sign out, role guards, redirect back after login, registration, duplicate email |
| `02-patient` | booking-form validation, booking an urgent visit, tracking it, cancelling a request |
| `03-doctor` | dashboard, schedule, adding, pausing and removing availability, invalid hours, completing a visit |
| `04-admin` | analytics, queue ranking and the "Why" dialog, override with audit trail, rejecting a request, creating, deactivating and reactivating a user |
| `05-scheduling-workflow` | the full story: patient books, admin runs the scheduler, the score formula is checked, patient sees the proposal, doctor accepts and rejects, admin confirms, a rejected slot is never re-offered, patient sees the confirmation |
| `06-api` | 401 and 403 rules, tampered tokens, booking validation (422), patient data isolation, double-booking refusal (409), audit log, deactivated login (403) |
| `07-dataset` | loads `datasets/clinic` into the test DB, then checks analytics volume, ~75-request queue, explained unplaceable cases, a full scheduler run with no double bookings, and dataset logins |
| `08-admin-controls` | urgency change from the queue (audited, 403/409 rules), expired-token refusal and redirect, dark mode toggle and persistence, scheduler weights (validation, 403, audit, stored on new recommendations, earlier ones unchanged), and the capacity report |

## Playwright MCP

The project also registers the Playwright MCP server in `../.mcp.json`, so an MCP-capable
development tool can drive a browser interactively. It is pinned to `@playwright/mcp@0.0.85`,
runs Chromium and uses an isolated profile.
