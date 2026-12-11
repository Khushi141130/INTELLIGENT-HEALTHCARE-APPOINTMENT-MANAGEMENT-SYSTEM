#!/usr/bin/env bash
# Stop the Jeevan HealthCare background service and remove it from login.
set -uo pipefail
UID_NUM="$(id -u)"
for label in com.jeevanhealthcare.api com.jeevanhealthcare.web; do
  launchctl bootout "gui/$UID_NUM/$label" 2>/dev/null && echo "Stopped $label"
  rm -f "$HOME/Library/LaunchAgents/$label.plist"
done
echo "Removed. Start the app by hand with ./start-demo.sh when you need it."
