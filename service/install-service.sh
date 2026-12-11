#!/usr/bin/env bash
# Run Jeevan HealthCare as a macOS background service (two LaunchAgents).
#
#   service/install-service.sh     install and start: API on 8000, website on 5173
#   service/uninstall-service.sh   stop and remove
#
# Both servers start when you log in, restart within seconds if they crash,
# and keep running when Terminal or Claude is closed.
# Logs: ~/Library/Logs/JeevanHealthCare/{api,web}.log
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
AGENTS="$HOME/Library/LaunchAgents"
LOGS="$HOME/Library/Logs/JeevanHealthCare"
PY="$ROOT/backend/.venv/bin/python"
NODE="$(command -v node || true)"
VITE="$ROOT/frontend/node_modules/vite/bin/vite.js"
UID_NUM="$(id -u)"

[ -x "$PY" ] || { echo "Missing $PY. Create the backend venv first (see README)."; exit 1; }
[ -n "$NODE" ] || { echo "Node.js not found on PATH."; exit 1; }
[ -f "$VITE" ] || { echo "Missing $VITE. Run: cd frontend && npm install"; exit 1; }

mkdir -p "$AGENTS" "$LOGS"

write_plist() {  # label, working dir, log name, program args...
  local label=$1 dir=$2 log=$3; shift 3
  local args=""
  for a in "$@"; do args+="    <string>$a</string>"$'\n'; done
  cat > "$AGENTS/$label.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$label</string>
  <key>ProgramArguments</key>
  <array>
$args  </array>
  <key>WorkingDirectory</key><string>$dir</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key><string>$(dirname "$NODE"):/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin</string>
  </dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>5</integer>
  <key>StandardOutPath</key><string>$LOGS/$log.log</string>
  <key>StandardErrorPath</key><string>$LOGS/$log.log</string>
</dict>
</plist>
EOF
}

write_plist com.jeevanhealthcare.api "$ROOT/backend" api \
  "$PY" -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
write_plist com.jeevanhealthcare.web "$ROOT/frontend" web \
  "$NODE" "$VITE" --port 5173 --strictPort

for label in com.jeevanhealthcare.api com.jeevanhealthcare.web; do
  launchctl bootout "gui/$UID_NUM/$label" 2>/dev/null || true
done

for port in 8000 5173; do
  if lsof -nP -iTCP:$port -sTCP:LISTEN >/dev/null 2>&1; then
    echo "Port $port is in use by another program. Stop it (for example the npm run dev window), then run this again."
    lsof -nP -iTCP:$port -sTCP:LISTEN
    exit 1
  fi
done

for label in com.jeevanhealthcare.api com.jeevanhealthcare.web; do
  launchctl bootstrap "gui/$UID_NUM" "$AGENTS/$label.plist"
done

printf "Waiting for the app"
for _ in $(seq 1 40); do
  if curl -fs http://localhost:5173/api/health >/dev/null 2>&1; then
    echo; echo "Running: http://localhost:5173  (starts automatically at login)"; exit 0
  fi
  printf "."; sleep 1
done
echo; echo "Not answering yet. Check the logs in $LOGS"; exit 1
