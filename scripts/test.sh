#!/usr/bin/env bash
# Run every automated test suite that does not need running servers.
set -euo pipefail
cd "$(dirname "$0")/.."
# Absolute path, so it still works after "cd backend"; falls back to python3 on PATH.
if [ -x backend/.venv/bin/python ]; then PY="$PWD/backend/.venv/bin/python"; else PY="$(command -v python3)"; fi
echo "== Prolog (plunit) =="; (cd backend && swipl -q -g "consult('prolog/tests/access_tests.pl'), run_tests" -t halt)
echo "== Backend (pytest) =="; (cd backend && "$PY" -m pytest -q)
echo "== Frontend (vitest) =="; (cd frontend && npm test --silent)
echo "Browser tests: start the servers (see README) then: cd frontend && npm run test:e2e"
