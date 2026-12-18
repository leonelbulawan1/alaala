#!/usr/bin/env bash
# Run every automated test suite that does not need running servers.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=backend/.venv/bin/python; [ -x "$PY" ] || PY=python3
echo "== Prolog (plunit) =="; (cd backend && swipl -q -g "consult('prolog/tests/access_tests.pl'), run_tests" -t halt)
echo "== Backend (pytest) =="; (cd backend && "../$PY" -m pytest -q)
echo "== Frontend (vitest) =="; (cd frontend && npm test --silent)
echo "Browser tests: start the servers (see README) then: cd frontend && npm run test:e2e"
