#!/usr/bin/env bash
# Open the read-only database explorer at http://localhost:8090 (like MongoDB Compass for this SQLite file).
# Safe while the app is running. Press Ctrl+C to stop it.
cd "$(dirname "$0")" && exec backend/.venv/bin/python datasets/tools/db_viewer.py "$@"
