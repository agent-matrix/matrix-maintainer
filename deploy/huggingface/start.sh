#!/usr/bin/env bash
# Start the FastAPI backend and the Next.js frontend; if either exits, stop
# the other so the Space restarts instead of serving half an app.
set -uo pipefail   # no -e: a failed child must still reach the cleanup below

backend=""
frontend=""
cleanup() {
  kill $backend $frontend 2>/dev/null || true
  wait $backend $frontend 2>/dev/null || true
}
trap 'cleanup; exit 143' TERM INT

uvicorn backend.main:app --host 127.0.0.1 --port 8000 &
backend=$!

cd /app/.frontend
# The local Next.js package, run by Node directly: nothing is fetched at start.
node node_modules/next/dist/bin/next start -p 7860 -H 0.0.0.0 &
frontend=$!

status=0
wait -n "$backend" "$frontend" || status=$?
echo "start.sh: a process exited (status $status); stopping the other" >&2
cleanup
exit "$status"
