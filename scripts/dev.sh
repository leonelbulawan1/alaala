#!/usr/bin/env bash
# Start backend (:8000) and frontend (:5173). Ctrl+C stops both.
set -euo pipefail
cd "$(dirname "$0")/.."
# Absolute path, so it still works after "cd backend"; falls back to python3 on PATH.
if [ -x backend/.venv/bin/python ]; then PY="$PWD/backend/.venv/bin/python"; else PY="$(command -v python3)"; fi
(cd backend && "$PY" -m uvicorn app.main:app --reload --port 8000) &
BACK=$!
trap 'kill $BACK 2>/dev/null' EXIT
cd frontend && npm run dev
