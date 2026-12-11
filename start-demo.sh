#!/usr/bin/env bash
# Start Jeevan HealthCare for a live demo: the API (port 8000) and the website (port 5173).
#
#   ./start-demo.sh           start both servers with the current data
#   ./start-demo.sh --reset   reload the Khushi Clinic data first (the old database is backed up)
#
# Leave this window open while you present. Press Ctrl+C to stop both servers.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
PY="$ROOT/backend/.venv/bin/python"
API_PORT=8000
WEB_PORT=5173

say() { printf '\n\033[1;34m%s\033[0m\n' "$*"; }
fail() { printf '\n\033[1;31m%s\033[0m\n' "$*"; exit 1; }

[ -x "$PY" ] || fail "backend/.venv is missing. Run: cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt"
[ -d "$ROOT/frontend/node_modules" ] || fail "frontend/node_modules is missing. Run: cd frontend && npm install"

# If the background service (service/install-service.sh) is installed, it already runs both servers.
if launchctl print "gui/$(id -u)/com.jeevanhealthcare.api" >/dev/null 2>&1; then
  if [ "${1:-}" = "--reset" ]; then
    say "Reloading the Khushi Clinic data (a backup goes to backend/backups/)"
    "$PY" "$ROOT/datasets/tools/load_dataset.py" --reset
    launchctl kickstart -k "gui/$(id -u)/com.jeevanhealthcare.api"
    until curl -fs "http://localhost:$WEB_PORT/api/health" >/dev/null 2>&1; do sleep 1; done
  fi
  say "The background service is running the app: http://localhost:$WEB_PORT"
  open "http://localhost:$WEB_PORT" 2>/dev/null || true
  exit 0
fi

for port in $API_PORT $WEB_PORT; do
  if lsof -nP -iTCP:$port -sTCP:LISTEN >/dev/null 2>&1; then
    fail "Port $port is already in use, so the app may already be running. Open http://localhost:$WEB_PORT, or stop the other server first."
  fi
done

if [ "${1:-}" = "--reset" ]; then
  say "Reloading the Khushi Clinic data (a backup goes to backend/backups/)"
  "$PY" "$ROOT/datasets/tools/load_dataset.py" --reset
fi

cleanup() {
  say "Stopping the servers"
  kill "$API_PID" "$WEB_PID" 2>/dev/null || true
  wait 2>/dev/null || true
}
trap cleanup EXIT INT TERM

say "Starting the API on port $API_PORT"
(cd "$ROOT/backend" && exec "$PY" -m uvicorn app.main:app --port $API_PORT --log-level warning) &
API_PID=$!

say "Starting the website on port $WEB_PORT"
(cd "$ROOT/frontend" && exec npm run dev -- --port $WEB_PORT --strictPort) &
WEB_PID=$!

for _ in $(seq 1 60); do
  if curl -fs "http://localhost:$WEB_PORT/api/health" >/dev/null 2>&1; then
    say "Ready: http://localhost:$WEB_PORT   (accounts in ACCOUNTS.md, demo steps in DEMO.md)"
    open "http://localhost:$WEB_PORT" 2>/dev/null || true
    wait
    exit 0
  fi
  sleep 1
done
fail "The servers did not answer within 60 seconds. Read the messages above."
