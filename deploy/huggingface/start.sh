#!/usr/bin/env bash
# Start the FastAPI backend and the Next.js frontend; if either exits, stop
# the other so the Space restarts instead of serving half an app.
set -euo pipefail

uvicorn backend.main:app --host 127.0.0.1 --port 8000 &
backend=$!

cd /app/.frontend
# The local Next.js package, run by Node directly: nothing is fetched at start.
node node_modules/next/dist/bin/next start -p 7860 -H 0.0.0.0 &
frontend=$!

trap 'kill "$backend" "$frontend" 2>/dev/null || true' TERM INT
wait -n "$backend" "$frontend"
status=$?
kill "$backend" "$frontend" 2>/dev/null || true
exit "$status"
