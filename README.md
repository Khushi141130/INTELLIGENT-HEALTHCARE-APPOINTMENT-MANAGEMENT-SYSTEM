# Jeevan HealthCare: Intelligent Appointment Management

Explainable, priority based appointment scheduling for clinics. Patients request visits, an engine ranks and places them, and every recommendation shows the scores and reasoning behind it.

**Stack:** React 18 + Vite + Tailwind CSS 3 + Recharts, FastAPI, SQLAlchemy 2 + SQLite, JWT auth, React Context for state.

## Run it

**For a live demo:** `./start-demo.sh --reset` reloads the clinic data, starts both servers, and opens http://localhost:5173. The 3-minute demo script is in [DEMO.md](DEMO.md).

**See the database:** `./show-database.sh` opens a read-only explorer for `backend/khushi_healthcare.db` at http://localhost:8090 (tables, rows as a table or JSON, columns, foreign keys, SELECT queries). Standard library only.

**Always on (macOS):** `service/install-service.sh` installs both servers as LaunchAgents that start at login and restart if they crash; `service/uninstall-service.sh` removes them.

For a first-time setup, use two terminals. Python 3.10+ and Node 18+.

```bash
# 1. API  (http://127.0.0.1:8000, docs at /docs)
cd backend
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload

# 2. Web app  (http://localhost:5173, proxies /api to port 8000)
cd frontend
npm install
npm run dev
```

The database file and demo data are created on first start.

| Role | Email | Password |
|---|---|---|
| Administrator | admin@khushi.health | Admin@123 |
| Doctor (Cardiology) | aarav.mehta@khushi.health | Doctor@123 |
| Patient | patient@khushi.health | Patient@123 |

Other doctors use `firstname.lastname@khushi.health` with the same password. Set `SECRET_KEY` before deploying (see `backend/.env.example`).

**Tests for the scheduling engine** (no web framework needed): `cd backend && python tests/run_tests.py` or `pytest`.

**End-to-end tests** (Playwright, 56 tests in 8 spec files, own throwaway stack on ports 8100/5180): `cd e2e && npm install && npm test`. See `e2e/README.md`.

**Demo dataset and engine scenarios:** `backend/.venv/bin/python datasets/tools/load_dataset.py --reset` loads a realistic 16-doctor, 156-patient clinic (with a backup first). `datasets/tools/run_scenarios.py` checks 16 engine scenarios. See `datasets/README.md`. Every login is listed in `ACCOUNTS.md`.

## What each role can do

- **Patient:** register and sign in, book (specialty, preferred date, time window, duration, urgency, flexible days), track status on a timeline, cancel, and view recommendations with their scores.
- **Doctor:** manage weekly or one-off availability (pause or delete blocks), see assigned appointments, accept or reject recommendations, complete or cancel visits, and view a weekly schedule.
- **Administrator:** analytics dashboard, priority queue with live score preview, run the scheduler (optionally auto confirm), review and confirm or reject recommendations, override decisions, reject requests, change urgency, manage users, and browse audit logs. **Scheduler settings** changes the scoring weights (a reason is required, every change is audited, and the screen shows what those weights did in the weight-sensitivity runs). The **Capacity** report groups the reasons pending requests cannot be placed by specialty, beside each specialty's provider hours. The **Insights** page charts the evaluation (Section 9 of the report: FCFS vs priority-only vs the engine, by load, urgency, waiting time, specialty and runtime) from the saved files in `datasets/results/`, served by `GET /api/admin/insights`.

## Scheduling engine (`backend/app/scheduler.py`)

Pure Python with no database imports, so it is unit tested in isolation.

1. **Hard constraints.** A slot is only a candidate if the doctor matches the specialty, is available (weekly or dated block), the slot sits inside the preferred window and flexible date range, fits the full duration on a 15 minute grid, is in the future, was not already rejected for this request, and overlaps no existing appointment or pending recommendation for the doctor or the patient.
2. **Priority score** = `0.50 x Urgency + 0.30 x Waiting + 0.20 x Availability fit`, each on 0 to 100. These are the default weights; an administrator can change them on the Scheduler settings page (each 0 to 1, summing to 1). Weights never affect feasibility, because hard constraints are checked first.
   - Urgency: routine 25, soon 50, urgent 75, critical 100.
   - Waiting: hours since submission, reaching 100 at 7 days.
   - Availability fit: 70% date proximity to the preferred date, 30% earliness within the window.
3. **Tie breaking.** Equal totals go to the oldest request, then the lowest request ID.
4. **Explanation.** Each recommendation stores the three scores, total, doctor, slot, queue position, the weights and engine version (`ALGORITHM_VERSION`) that produced it, and a plain language reason (including which tie break applied). Requests that cannot be placed say which constraint blocked them, with a reason code (`BLOCKING_REASONS`) the capacity report groups by specialty.

Allocation is greedy: the request whose best slot scores highest is placed first, its slot is reserved, other requests lose overlapping candidates, and the loop repeats. Urgency and waiting belong to the request, availability fit belongs to the slot, so each request is represented by its best slot.

**Workflow:** pending request, admin runs scheduler, recommendation `proposed` (request `recommended`), then the doctor or admin accepts (appointment `confirmed`) or rejects (request returns to `pending` and that slot is never offered again for it).

**Override:** the administrator picks any doctor and time with a required reason. Double bookings are always blocked; availability, window and specialty can be bypassed, and exactly what was bypassed is written into the recommendation and the audit log.

## Folder structure

```
backend/
  app/
    main.py            app, CORS, startup (create tables + seed)
    config.py          env settings
    database.py        engine, session, SQLite foreign keys
    models.py          10 SQLAlchemy models (9 workflow tables + scheduler_settings)
    migrate.py         startup migration for older databases
    schemas.py         request validation (Pydantic)
    serializers.py     ORM to JSON
    security.py        bcrypt + JWT
    deps.py            auth and role dependencies
    audit.py           audit log helper
    scheduler.py       pure scheduling engine
    services.py        confirm, reject, cancel, override, run scheduler
    seed.py            demo data
    routers/           auth, lookup, patient, doctor, admin
  tests/               engine unit tests
frontend/src/
  api/client.js        fetch wrapper with JWT
  context/             Auth, Theme (dark mode), Toast
  hooks/useFetch.js
  components/          AppShell (sidebar), ui, Recommendation (score breakdown), OverrideModal
  pages/               Login, Register, patient/, doctor/, admin/
```

## Database schema

```
users(id, email*, full_name, hashed_password, role, is_active, created_at)
specialties(id, name*, description)
doctors(id, user_id*->users, specialty_id->specialties, bio, years_experience)
patients(id, user_id*->users, phone, date_of_birth, medical_notes)
availability(id, doctor_id->doctors, day_of_week?, specific_date?, start_time, end_time, is_active)
appointment_requests(id, patient_id->patients, specialty_id->specialties, preferred_date,
    window_start, window_end, duration_minutes, flexibility_days, urgency, reason,
    status[pending|recommended|confirmed|rejected|cancelled], rejection_reason, created_at, updated_at)
appointments(id, request_id->appointment_requests, doctor_id, patient_id, start_time, end_time,
    status[confirmed|completed|cancelled], source[engine|admin_override], confirmed_by_id->users, notes, created_at)
scheduling_recommendations(id, request_id, doctor_id, slot_start, slot_end, urgency_score,
    waiting_score, availability_score, total_score, queue_rank, reason, source,
    status[proposed|accepted|rejected|overridden|superseded], decided_by_id->users, decided_at, decision_note, created_at)
audit_logs(id, user_id->users, actor_email, actor_role, action, entity_type, entity_id, details(JSON), created_at)
```
`*` unique. All datetimes are clinic local time, stored without a timezone.

## API

All routes are under `/api`. Everything except register and login needs `Authorization: Bearer <token>`. Interactive docs: `/docs`.

| Area | Endpoints |
|---|---|
| Auth | `POST /auth/register` `POST /auth/login` `GET /auth/me` |
| Lookup | `GET /specialties` `GET /doctors?specialty_id=` |
| Patient | `POST /patient/requests` `GET /patient/requests` `GET /patient/requests/{id}` `POST /patient/requests/{id}/cancel` `GET /patient/recommendations` `GET /patient/appointments` |
| Doctor | `GET/POST /doctor/availability` `PATCH/DELETE /doctor/availability/{id}` `GET /doctor/appointments` `POST /doctor/appointments/{id}/complete` `POST /doctor/appointments/{id}/cancel` `GET /doctor/recommendations` `POST /doctor/recommendations/{id}/accept` `POST /doctor/recommendations/{id}/reject` `GET /doctor/schedule?start=&days=` |
| Admin | `GET /admin/analytics` `GET /admin/insights` `GET /admin/capacity` `GET/PUT /admin/settings/scheduler` `GET /admin/settings/scheduler/history` `GET /admin/settings/scheduler/sensitivity` `GET /admin/queue` `POST /admin/scheduler/run` `GET /admin/requests` `POST /admin/requests/{id}/reject` `PATCH /admin/requests/{id}/urgency` `GET /admin/requests/{id}/candidates` `POST /admin/requests/{id}/override` `GET /admin/recommendations` `POST /admin/recommendations/{id}/confirm` `POST /admin/recommendations/{id}/reject` `GET /admin/appointments` `POST /admin/appointments/{id}/cancel` `GET /admin/audit-logs` `GET/POST /admin/users` `PATCH /admin/users/{id}` |

## Notes and limits

- Public sign up creates patients only. Doctors and admins are created by an administrator.
- SQLite suits a single clinic and demos. For production, set `DATABASE_URL` to PostgreSQL and add Alembic migrations (tables are created with `create_all` today; `app/migrate.py` adds the weights and engine version columns to older databases on startup and backfills earlier recommendations with the default weights).
- JWTs are kept in `localStorage` for simplicity; use httpOnly cookies if you need stronger XSS protection.
- Appointment times are clinic local. Multi timezone clinics would need timezone aware datetimes.
- Medical data needs compliance review (HIPAA, GDPR or local rules) before real patient use.
