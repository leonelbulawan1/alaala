#!/usr/bin/env bash
# One-time setup for macOS / Linux. Run from the repository root:  bash scripts/setup.sh
set -euo pipefail
cd "$(dirname "$0")/.."
[ -f .env ] || { cp .env.example .env; python3 - <<'PY'
import re, secrets, pathlib
p = pathlib.Path(".env"); s = p.read_text()
p.write_text(re.sub(r"^ALAALA_SECRET_KEY=.*$", "ALAALA_SECRET_KEY=" + secrets.token_urlsafe(48), s, flags=re.M))
PY
echo "Created .env with a random secret key"; }
python3 -m venv backend/.venv
backend/.venv/bin/pip install -q --upgrade pip
backend/.venv/bin/pip install -q -r backend/requirements.txt
(cd backend && .venv/bin/python -m app.seed)
(cd frontend && npm install)
backend/.venv/bin/python scripts/check_environment.py || true
echo "Setup finished. Start the app with: bash scripts/dev.sh"
