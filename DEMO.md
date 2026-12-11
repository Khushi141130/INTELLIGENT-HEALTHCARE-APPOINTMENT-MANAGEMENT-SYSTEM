# Live demo guide

Jeevan HealthCare, the CS 687 capstone demo for the ARS Capstone Symposium. The demo takes 3 minutes and follows slide 15: a patient asks for a visit, the administrator runs the scheduler and reads the explanation, and a doctor confirms.

All data are synthetic. Passwords and emails are in [ACCOUNTS.md](ACCOUNTS.md).

## 0. The app runs on its own

The app is installed as a background service on this Mac. Both servers start when you log in and restart by themselves within seconds if they crash, so you don't need to keep a Terminal window open. Just open http://localhost:5173.

| To | Run |
|---|---|
| Install the service (done once) | `service/install-service.sh` |
| Remove it | `service/uninstall-service.sh` |
| Restart both servers | `launchctl kickstart -k gui/$(id -u)/com.jeevanhealthcare.api` (and `...web`) |
| Read the logs | `tail ~/Library/Logs/JeevanHealthCare/api.log` |

## 1. Fifteen minutes before

Open Terminal and run one command. With the service installed, it reloads the data and restarts the API. Without it, it starts both servers:

```bash
cd ~/Desktop/Capstone/khushi-healthcare && ./start-demo.sh --reset
```

- `--reset` reloads the Khushi Clinic data, so every persona is back in its starting state (75 pending requests, no recommendations yet). The old database is copied to `backend/backups/` first.
- When it prints **Ready**, the browser opens at http://localhost:5173.
- **Leave that Terminal window open.** Closing it, or pressing Ctrl+C, stops the app.
- Without `--reset`, `./start-demo.sh` starts the servers with the data as they are.

Then:

1. In Chrome, close other tabs and zoom to about 125% (Cmd and +) so the room can read the screen.
2. If you are signed in, press **Sign out**, so the demo starts on the sign-in screen.
3. Keep the slides open in a second window for questions.

## 2. The 3-minute script

The **Patient**, **Doctor**, and **Administrator** buttons under the sign-in form fill in the demo accounts. Press one, then **Sign in**.

| Time | Sign in as | Do this | Say this |
|---|---|---|---|
| 0:00 to 0:40 | **Patient** (Ananya Verma) | **Book appointment**: Dermatology, 15 minutes, keep the suggested date, urgency **Critical**, a short reason. Press **Submit request**. | "A patient asks for a visit: the specialty, a preferred date and time window, the visit length, and how urgent it is." |
| 0:40 to 1:20 | **Administrator** (sign out first) | **Appointment queue**: point to the new request, its rank and score bar, and the formula line. Press **Why** on it. Leave **Confirm automatically** unticked and press **Run scheduler**. | "Nothing is booked until I run it. Hard rules are checked first, then the score is 0.50 urgency + 0.30 waiting + 0.20 fit. A new critical request can rank below older ones, because waiting time counts too." |
| 1:20 to 2:10 | Administrator | **Recommendations**: find Ananya Verma's card. Point to the score bar, the three parts, the weights and engine version, and the reason. Press **Confirm**. | "Every recommendation shows how its score was built and why it got this slot. When I confirm, the server rechecks the slot before writing the appointment, so it can't double book." |
| 2:10 to 2:40 | **Doctor** (Dr. Aarav Mehta, sign out first) | **Recommendations**: press **Accept** on a cardiology proposal. | "Doctors decide on their own proposals with the same card, so every role reads the same explanation." |
| 2:40 to 3:00 | Administrator, if time allows | **Audit logs**, or **Capacity**. | "Every decision and override is recorded. The capacity report shows where provider time is short: neurology has one doctor, and no weight setting can fix that." |

Read the rank, score, and counts off the screen. They depend on the day the data were loaded, so don't quote numbers from a rehearsal.

## 3. If the professor asks for more

Each one takes under a minute, signed in as **Administrator**.

| Shows | Where | What to do |
|---|---|---|
| Override with a reason (UC-06) | Appointment queue | Find **Deepa Trivedi** (critical cardiology, one-hour window). After the run she stays unplaced with a stated reason. Press the shield icon (**Override**) on her row, pick a slot, type a reason. Then show the entry in **Audit logs**. |
| Waiting time prevents starvation | Appointment queue | **Naveen Das**: his routine General Medicine request has waited about 14 days and ranks above many more urgent requests. |
| Weights are an audited setting (R1) | Scheduler settings | Press the **Urgency-heavy** preset. The right panel shows what those weights did in the sensitivity runs. Saving needs a reason and is logged. Don't save during the demo, or the later cards will use the new weights. |
| Capacity before weights (R2) | Capacity | Blocked requests grouped by specialty and reason, beside free provider hours for the next 14 days. A dry run: nothing is booked. |
| Double-booking guard | Recommendations | If **Confirm** says "This slot was taken by another appointment", that is the 409 recheck at work. Reject that recommendation and run the scheduler again. |
| The database itself | Terminal | Run `./show-database.sh`. It opens http://localhost:8090: all 10 tables with row counts, rows as a table or as JSON documents, each table's columns and links, and example queries such as **Proof: no double bookings** and **Proof: passwords are hashed**. It is read-only and safe while the app runs. |
| Security rules | Any page | Sign in as a patient and type `/admin` in the address bar: the app sends the patient back to their own pages. Even if the page were reached, every admin API call checks the role and returns 403. |

## 4. Show the tests live (code walkthrough)

Each of these finishes in seconds:

```bash
cd ~/Desktop/Capstone/khushi-healthcare/backend && .venv/bin/python -m pytest -q
```

```bash
cd ~/Desktop/Capstone/khushi-healthcare && backend/.venv/bin/python datasets/tools/run_scenarios.py
```

The end-to-end suite takes about 2 minutes and runs on its own ports (8100 and 5180), so it can run while the demo app is open:

```bash
cd ~/Desktop/Capstone/khushi-healthcare/e2e && npx playwright test
```

## 5. If something goes wrong

| Problem | Fix |
|---|---|
| "Port 8000 is already in use" | The app is already running. Open http://localhost:5173. If it doesn't load, run `lsof -ti tcp:8000,5173 \| xargs kill`, then start again. |
| Sign-in says "The server ran into a problem" | The API isn't running. Run `service/install-service.sh` again, or check `~/Library/Logs/JeevanHealthCare/api.log`. |
| Sign-in shows "Internal Server Error" | The disk is probably full. Free a few GB, then restart. |
| The page is blank or keeps loading | Check that the Terminal window running `start-demo.sh` is still open, and reload the page. |
| The servers won't start at all | Switch to slide 6 and the screenshots in Appendix C of the report (`docs/screenshots/`). |

## 6. Starting the servers by hand

`start-demo.sh` runs these two commands. To run them yourself, use two Terminal windows:

```bash
cd ~/Desktop/Capstone/khushi-healthcare/backend && .venv/bin/python -m uvicorn app.main:app --port 8000
```

```bash
cd ~/Desktop/Capstone/khushi-healthcare/frontend && npm run dev
```
