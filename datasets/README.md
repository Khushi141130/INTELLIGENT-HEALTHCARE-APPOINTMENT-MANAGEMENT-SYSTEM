# Datasets

Two kinds of test data for Jeevan HealthCare, built for the capstone demo and its evaluation.

| Folder | What it is | Used for |
|---|---|---|
| `clinic/` | **Khushi Clinic**, a realistic synthetic dataset for one clinic: 16 doctors, 156 patients, about 2 weeks of history, 3 weeks of bookings and a 75-request queue | The live demo: analytics, queue, scheduler run, every role's pages |
| `scenarios/` | 16 small, hand-built **engine scenarios**, each proving one rule, with the expected result written in | Evidence that the engine behaves as designed (pass or fail) |
| `results/` | Generated tables: scenario results and a scaling benchmark | Slides and the report |
| `tools/` | Generator, loader, scenario runner, benchmark | Rebuilding everything above |

No real patient data is used anywhere. Real clinical records cannot be used in a student project
without ethics approval and HIPAA/GDPR controls, and the public datasets close to this problem do
not contain what this engine needs. The best known, the Kaggle *Medical Appointment No Shows* set
(110,527 appointments, Brazil, 2016), has no doctor availability, no time windows and no urgency.
So the data is **synthetic, with its shape taken from published statistics** (below). That is the
standard approach for scheduling research.

## Quick start

Run these from the project root, using the backend's Python.

```bash
# Load the clinic dataset into the demo database (backs it up to backend/backups/ first)
backend/.venv/bin/python datasets/tools/load_dataset.py --reset

# Check the engine against all 16 scenarios -> datasets/results/scenario_results.md
backend/.venv/bin/python datasets/tools/run_scenarios.py

# Scaling benchmark -> datasets/results/benchmark.md
backend/.venv/bin/python datasets/tools/benchmark.py

# FCFS vs priority-only vs proposed engine (30 seeds x 2 loads, independent validator)
#   -> datasets/results/comparison/ (CSV, summary.json, checksums.txt)
backend/.venv/bin/python datasets/tools/compare_baselines.py

# API response times on a throwaway copy of the clinic (port 8200)
backend/.venv/bin/python datasets/tools/measure_api.py

# Paper figures from the comparison results (needs matplotlib) -> datasets/results/figures/
python3 datasets/tools/make_figures.py

# Rebuild the clinic CSVs (deterministic: same seed, same files)
backend/.venv/bin/python datasets/tools/generate_clinic.py
```

Run the loader again (with `--reset`) any time you want to put the demo back to its starting
state, for example right before presenting. The API can stay running.

## 1. Khushi Clinic (`clinic/`)

| File | Rows | Contents |
|---|---|---|
| `doctors.csv` | 16 | name, email, specialty, years of experience, weekdays, hours. `source` = `seed` (already in the app) or `dataset` (added) |
| `patients.csv` | 150 | name, email, phone (fictional 555-01xx), date of birth, age band |
| `appointments_history.csv` | 662 | past visits: the request (window, duration, urgency, flexibility) plus the appointment, `completed` or `cancelled` |
| `appointments_upcoming.csv` | 883 | confirmed visits over the next 3 weeks |
| `requests_pending.csv` | 65 | the scheduling queue. `waiting_hours` = time since submission. 5 rows tagged `EDGE:` in `note` |
| `requests_closed.csv` | 10 | rejected (with reason) and cancelled requests, for the status chart |
| `manifest.json` | | seed, parameters, and the realised statistics |

Together with the app's built-in seed this gives about 1,640 requests, about 1,550 appointments,
75 pending requests and 55% average doctor utilisation over the next two weeks.

**Calendar.** Dates in the CSVs are relative to a fixed Monday (`anchor_monday`). The loader shifts
them by whole weeks, so weekdays still line up with doctor schedules. History always lands in the
past and bookings in the future, whatever day you load it. Pending requests get
`created_at = now - waiting_hours`.

**Edge cases in the queue** (these give the demo something to explain):

| Edge case | What the engine does |
|---|---|
| Neurology on a Monday with no flexible days (the neurologist works Tue to Thu) | Not placed: "No matching doctor is available on the preferred date…" |
| Dermatology preferred on a Saturday | Not placed: no availability |
| **Critical** cardiology with a 16:00 to 17:00 window, a 60-minute visit and no flexibility | Not placed: every slot already booked. Use an **admin override** |
| Orthopedics only during the 13:00 to 14:00 lunch break | Not placed: "not for a 45 minute visit inside the preferred window" |
| Routine request waiting about 14 days | Ranked about #20 of 75: waiting time stops it being starved |

### Where the numbers come from

| Parameter | Value used | Basis |
|---|---|---|
| Specialty mix | General Medicine 42%, Pediatrics 14% (primary care 56%); Cardiology 10%, Dermatology 9%, Neurology 6% (medical 25%); Orthopedics 19% (surgical) | CDC NCHS **NAMCS 2018**, Table 1 (p. 3): primary care 51.2%, medical specialties 25.1%, surgical specialties 23.7% of US office visits. The clinic has one surgical specialty, so its share is lower |
| Visit length | Mostly 30 min; 15 min for quick visits; 45 to 60 min for cardiology, neurology and orthopedics | Published visit-duration data: established patients about 22 min, new patients about 30 min; EHR timestamps from 21 million primary care visits: mean exam 18.0 min, 1.2 min longer than scheduled (Neprash et al., 2021, *Medical Care* 59(1), p. 62, doi:10.1097/MLR.0000000000001450). Rounded up to the app's 15-minute grid |
| Patient ages | 22% under 18, 38% 18 to 44, 23% 45 to 64, 17% 65+ | Approximate US population shape (Census). Pediatrics requests come only from under-18s |
| Urgency mix | routine 30%, soon 45%, urgent 20%, critical 5% | **Assumption.** Outpatient clinics have no national triage standard. Shaped like ED acuity data, where the middle level dominates (~42% at ESI level 3 in NHAMCS-derived studies) and the most acute level is rare |
| Request to confirmation delay | Log-normal, median 18 h | **Assumption** |
| Late cancellations | 8% of past visits | **Assumption.** For context, outpatient **no-show** rates average about 23% in a 105-study review (range 12 to 42%) and about 20% in the Kaggle Brazil set. The app has no no-show status yet: see *Future work* |
| How far ahead patients book | 1 to 10 working days | **Compressed for the demo.** US new-patient waits average about 26 to 31 days (AMN Healthcare 2025 survey, pp. 5–6: 31 days on average across 15 metros, up from 26 in 2022; cardiology 32.7 days, orthopedic surgery 12 days). The demo keeps everything inside the app's 2-week analytics window |
| Booking curve | about 66%, 44%, 25% of hours booked in weeks 1, 2, 3 | **Assumption:** near weeks fill first. Cardiology is set tightest so contention shows |

**Presenting this honestly.** The trend charts come from *synthetic* history drawn from a fixed
distribution. They show the dashboard working. They are **not** evidence that the system reduced
waiting times. Claim only what the scenarios and the benchmark measure.

## 2. Engine scenarios (`scenarios/`)

Each JSON file has the inputs (doctors, availability, existing bookings, requests with waiting
time) and an `expect` block written by hand from the scoring formula **before** the engine was
run. `run_scenarios.py` feeds them to the real engine (`backend/app/scheduler.py`) and fails if
any expectation does not hold. A deliberately wrong expectation is reported as a failure.

| ID | Shows |
|---|---|
| S01 | Urgency outranks waiting: critical (2 h) beats routine (6 days) for the only slot |
| S02 | Anti-starvation: medium after 7 days beats a fresh urgent request |
| S03 | Tie-break 1: equal score, the older request wins (even with a higher ID) |
| S04 | Tie-break 2: same score and time, the lower ID wins |
| S05 | Contention: the loser moves to 9:30 and its fit drops from 100 to 70 |
| S06 | Flexible days: placed the next day, fit 65 |
| S07 | A patient is never double booked across specialties |
| S08 to S10 | Hard constraints: no doctor for the specialty, no availability, window outside working hours. Each gives its own explanation |
| S11 | Existing appointments are respected |
| S12 | A slot rejected for a request is never offered again |
| S13 | Past slots are skipped (same-day request at 10:05 goes to 10:15) |
| S14 to S15 | The best doctor is chosen; equal doctors go to the lowest ID |
| S16 | Overload: 10 one-hour requests for 4 hours. Exactly the top 4 by score are placed |

**Current result: 16 / 16 pass** (`results/scenario_results.md` has every score and the engine's
own explanation for each request).

## 3. Benchmark (`results/benchmark.md`)

The engine runs on the clinic's real schedule (16 doctors, 45% already booked) with 25 to 800
pending requests. On an Apple-silicon laptop: **100 requests in about 0.1 s, 400 in about 0.7 s,
800 in about 1.7 s**. Critical requests stay at 100% placed up to 400. The placement rate falls
only when demand exceeds free hours in the requested windows.

## Suggested slides

1. **Data:** why synthetic data, and the sources table above (be open about the assumptions).
2. **Correctness:** the 16-scenario table (all pass) plus one worked example (S16 or S01) showing the score breakdown.
3. **Explainability:** the queue's "Why" dialog, and the edge cases each giving a different reason.
4. **Live demo:** load the dataset, then admin queue, run scheduler, doctor accepts, patient sees the confirmation. Personas are in `ACCOUNTS.md`.
5. **Scale:** the benchmark table.
6. **Quality:** 16 unit tests, 16 scenarios and 46 browser E2E tests (`e2e/`).
7. **Future work:** no-show tracking (about 20 to 23% in the literature) and no-show-aware overbooking; time zones; PostgreSQL.

## Sources

- CDC NCHS, National Ambulatory Medical Care Survey summary tables: [2012](https://www.cdc.gov/nchs/data/ahcd/namcs_summary/2012_namcs_web_tables.pdf), [2016](https://www.cdc.gov/nchs/data/ahcd/namcs_summary/2016_namcs_web_tables.pdf), [2018](https://www.cdc.gov/nchs/data/ahcd/namcs_summary/2018-namcs-web-tables-508.pdf)
- Dantas et al., *No-shows in appointment scheduling: a systematic literature review* (Health Policy, 2018): [PubMed 29482948](https://www.pubmed.gov/29482948/)
- *Evaluation of no-show rate in outpatient clinics with open access scheduling: a systematic review* (Health Science Reports, 2024): [PMC11231932](https://pmc.ncbi.nlm.nih.gov/articles/PMC11231932/)
- AMN Healthcare 2025 survey of physician appointment wait times: [report PDF](https://www.amnhealthcare.com/siteassets/amn-insights/physician/ps-2025-physician-appt-wait-times---wp-v6.pdf). Earlier rounds: [2022 report (WSHA)](https://wsha.org/wp-content/uploads/mha2022waittimesurveyfinal.pdf), [2025 summary](https://www.santelog.com/actualites-sante-nasdaq/new-survey-shows-physician-appointment-wait-times-surge-19-2022-48-2004), [orthopedics](https://www.beckersspine.com/orthopedic/average-orthopedic-surgeon-wait-time-up-48-since-2017/), [cardiology](https://cardiovascularbusiness.com/topics/patient-care/new-patients-face-3-week-wait-visit-cardiologists)
- Visit duration: [PMC3348598 (table 3)](https://pmc.ncbi.nlm.nih.gov/articles/PMC3348598/table/T3), [Wolters Kluwer EHR study of 21M visits](https://www.wolterskluwer.com/en/news/how-long-do-doctor-visits-last-electronic-health-records-provide-new-data-on-time-with-patients)
- Triage acuity: [NHAMCS validation of the Emergency Severity Index](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC6123086/), [Western Journal of Emergency Medicine, 2020](https://doaj.org/article/54bd09b5c2ed4b0b844e2e7c6d5b39c8)
- Kaggle *Medical Appointment No Shows* (110,527 appointments, Vitória, Brazil, 2016), described in e.g. [this analysis](https://github.com/pranath/noshows)

Before citing a figure in the final report, check it against the original source. Some numbers
above come from survey summaries and secondary write-ups.
