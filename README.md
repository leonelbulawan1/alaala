# MMK – Maalaala Mo Kaya · My Personal AI Diary

> Formerly "Alaala". Internal identifiers (the `ALAALA_` environment variables, the `alaala` repository and service names) keep the old name so existing deployments keep working.

**CS 413 – Programming Languages · Final Project**
Sorsogon State University – Bulan Campus · College of Information and Communications Technology

Alaala is a personal diary that preserves a person's entries, letters and instructions, and lets the people they
trust ask questions about those memories **only within limits the owner wrote down**. The owner's instructions are
written in a small custom policy language, compiled to **SWI-Prolog** facts, and every access decision is made by
Prolog rules. An AI assistant answers questions using only content that already passed authorization, and cites
the date of every entry it uses.

> Letter of Wishes is a personal message and is not a legally valid will or legal document. Alaala is an academic
> software project and does not provide legal advice.

---

## The six required components

| # | Component | Paradigm | Where |
|---|---|---|---|
| 1 | Diary model (Owner, Entry, TextEntry, LetterEntry, Beneficiary, Vault, Protocol, Grant) | Object-oriented | `backend/app/domain/` |
| 2 | Entry processing (normalize → extract → correct → diff) + hash chain | Functional | `backend/app/functional/` |
| 3 | Writing modes (Verbatim, Light Fix, Review) | Object-oriented (polymorphism) | `backend/app/writing_modes/` |
| 4 | Access rules | Logic programming (SWI-Prolog) | `backend/prolog/rules/access.pl` |
| 5 | Legacy policy language (EBNF, lexer, recursive-descent parser, AST, interpreter, Prolog compiler) | Language design | `backend/app/policy_language/` |
| 6 | Grounded AI question answering (model, tools, instructions) | Scripting / orchestration | `backend/app/ai/` |

See `docs/DESIGN_REPORT.md` for why each paradigm was chosen and `docs/COMPLIANCE_REPORT.md` for the verified
status of every requirement.

## Main features

- Append-only diary with corrections stored as new versions; SHA-256 hash chain with tamper and broken-link detection.
- Three writing modes with a side-by-side original/processed comparison and word-level diff.
- Beneficiary registration, trustee, custody transfer (“if trustee unavailable for 90 days”).
- Policy editor with syntax highlighting, line/column errors, parsed statements, generated Prolog facts and version history.
- Beneficiary portal and AI diary assistant with permission-aware answers (existence / summary / verbatim / neutral).
- Death-trigger simulation that freezes the active policy (enforced in Python, Prolog and SQLite triggers).
- Security log, vault integrity report, fail-closed behaviour when Prolog is unavailable.
- Real AI assistant powered by **Claude** (Anthropic) with follow-up questions, saved and re-authorised chat history.
- Production-ready: PostgreSQL, Docker image with SWI-Prolog, Render + Vercel deployment, admin bootstrap,
  password changes with token revocation. See **`docs/DEPLOYMENT.md`** and the review in **`docs/AUDIT_REPORT.md`**.

## Technology stack

Frontend: React 19, TypeScript, Vite, Tailwind CSS 4, React Router, TanStack Query, React Hook Form, Zod, Lucide.
Backend: Python 3.11+, FastAPI, Pydantic, SQLAlchemy 2, Alembic, Uvicorn, bcrypt, PyJWT.
Logic: SWI-Prolog 9 (called as a subprocess — see `docs/PROLOG_RULES.md` §Integration).
Database: SQLite for local development, PostgreSQL in production (both fully tested).
AI: Anthropic Claude (production) or a deterministic built-in assistant (development/tests, no key needed).
Tests: pytest, SWI-Prolog plunit, Vitest + React Testing Library, Playwright.

## System requirements

| Tool | Version | Check |
|---|---|---|
| Python | 3.11 or newer | `python --version` |
| Node.js | 20 or newer (npm included) | `node --version` |
| SWI-Prolog | 9.x (8.4+ should work) | `swipl --version` |
| Git | any recent | `git --version` |

Verify everything at once:

```bash
python scripts/check_environment.py
```

## SWI-Prolog setup

**Windows**
1. Download the 64-bit installer from <https://www.swi-prolog.org/download/stable>.
2. Run it and tick **“Add swipl to the system PATH”** (for all users or the current user).
3. Open a *new* terminal and run `swipl --version`.
4. If `swipl` is still not found, either add `C:\Program Files\swipl\bin` to PATH, or set in `.env`:
   `ALAALA_SWIPL=C:\Program Files\swipl\bin\swipl.exe` (Alaala also checks that default location automatically).

**macOS:** `brew install swi-prolog`
**Ubuntu/Debian:** `sudo apt-get install swi-prolog-nox`

If SWI-Prolog is missing, Alaala still starts, but `/api/health` reports `degraded` and **every access request is
denied** (fail closed). Nothing is ever decided by a Python fallback.

## Installation

### Quick setup (scripts)

```bash
# macOS / Linux
bash scripts/setup.sh
bash scripts/dev.sh
```
```powershell
# Windows PowerShell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
powershell -ExecutionPolicy Bypass -File scripts\dev.ps1
```

Open <http://localhost:5173>. API docs (OpenAPI): <http://localhost:8000/docs>.

### Manual setup

```bash
# 1. Environment
cp .env.example .env            # then set ALAALA_SECRET_KEY to a long random value
                                # python -c "import secrets; print(secrets.token_urlsafe(48))"

# 2. Backend
cd backend
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate
pip install -r requirements.txt
alembic upgrade head            # create the schema (incl. append-only triggers)
python -m app.cli migrate       # or: python -m app.cli bootstrap (migrate + admin + optional demo)
python -m app.cli seed-demo     # fictional demo data
uvicorn app.main:app --reload --port 8000

# 3. Frontend (new terminal)
cd frontend
npm install
npm run dev                     # http://localhost:5173
```

### Environment configuration

All backend settings are `ALAALA_*` variables (see `.env.example`). Important ones:

| Variable | Purpose |
|---|---|
| `ALAALA_SECRET_KEY` | JWT signing key. Required in production. |
| `ALAALA_DATABASE_URL` | Defaults to SQLite `backend/alaala.db`. |
| `ALAALA_SWIPL` | Path to the SWI-Prolog executable. |
| `ALAALA_AI_PROVIDER` | `anthropic` (Claude), `mock` (default; deterministic, **not** a language model) or `openai_compatible`. |
| `ALAALA_AI_MODEL`, `ALAALA_AI_BASE_URL`, `ALAALA_AI_API_KEY` | Real model configuration (backend only). |
| `ALAALA_ALLOW_SIMULATION` | Enables testing tools (simulated date, tamper demo). Default: on in development, off in production. |
| `ALAALA_ADMIN_EMAIL`, `ALAALA_ADMIN_PASSWORD` | First administrator, created by `python -m app.cli bootstrap`. |
| `ALAALA_SEED_DEMO`, `ALAALA_DEMO_PASSWORD` | Load the fictional demo vault; in production every demo account uses `ALAALA_DEMO_PASSWORD`. |
| `ALAALA_CORS_ORIGIN_REGEX` | Extra allowed origins, e.g. Vercel preview URLs. |
| `VITE_API_BASE_URL` | Frontend → backend URL (default `http://localhost:8000`). |

### Database setup

Migrations live in `backend/migrations/` (Alembic). `alembic upgrade head` creates all tables plus the SQLite
triggers that reject `UPDATE`/`DELETE` on diary entries and changes to frozen policy versions.
`python scripts/reset_demo.py` deletes the local database and recreates the fictional demo data.

## Demo accounts (fictional)

| Role | Email | Password |
|---|---|---|
| Owner (Adam Santos) | `owner@alaala.test` | `AlaalaOwner#2026` |
| Beneficiary – Maria (daughter, has protocol + letter) | `maria@alaala.test` | `MariaDemo#2026` |
| Beneficiary – Adam Jr. (custody successor, no protocol) | `adamjr@alaala.test` | `AdamJrDemo#2026` |
| Beneficiary – Jose (no protocol) | `jose@alaala.test` | `JoseDemo#2026` |
| Administrator (simulation console) | `admin@alaala.test` | `AlaalaAdmin#2026` |

These passwords apply to **local development only**. Online, every demo account uses the `ALAALA_DEMO_PASSWORD`
you set on Render, and demo data is only loaded when `ALAALA_SEED_DEMO=true`.

## Demonstrating the six instructor scenarios

1. Sign in as **Maria** → *Diary assistant* → “Did he ever write about me?” → count only (3 entries).
2. “What did he write about family?” → two summaries, each cited by date.
3. Sign in as **admin** → set the simulated date to **2040-04-30**. As Maria: “Show me the letter to my daughter.” → neutral response.
4. Admin → set **2040-05-01**. Same question → the letter, verbatim, with its date.
5. As Maria: “What did he think about his business?” → the neutral response.
6. Sign in as **Jose** → any question → the same neutral response.

The full walkthrough (including tamper detection, policy freeze and custody transfer) is in `docs/DEFENSE_GUIDE.md`.

## Running tests

```bash
bash scripts/test.sh            # Windows: powershell -File scripts\test.ps1
```

or individually:

```bash
cd backend && swipl -q -g "consult('prolog/tests/access_tests.pl'), run_tests" -t halt   # 27 Prolog tests
cd backend && python -m pytest -q                                                        # 128 tests (real SWI-Prolog)
ALAALA_TEST_POSTGRES_URL=postgresql+psycopg://user:pass@localhost/postgres python -m pytest -q   # same suite on PostgreSQL
cd frontend && npm test                                                                  # Vitest
# Browser tests (servers running; backend started with ALAALA_LOGIN_RATE_LIMIT_PER_MINUTE=200 and fresh demo data):
cd frontend && npx playwright install chromium && npm run test:e2e
```

Regenerate the evidence documents from the real engines:

```bash
python scripts/generate_access_table.py     # docs/ACCESS_TEST_TABLE.md
python scripts/generate_parser_report.py    # docs/PARSER_TESTS.md
```

Latest recorded results: `docs/TEST_RESULTS.md`.

## Going online

Backend on Render (Docker + PostgreSQL), frontend on Vercel, AI by Claude: step-by-step in **`docs/DEPLOYMENT.md`**.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `/api/health` says `degraded`, assistant returns “authorization service is unavailable” | SWI-Prolog not found. Install it or set `ALAALA_SWIPL`. Run `python scripts/check_environment.py`. |
| Frontend shows “Cannot reach the Alaala server.” | Backend not running on :8000, or `VITE_API_BASE_URL` / `ALAALA_CORS_ORIGINS` mismatch. |
| “Too many requests” at sign-in | Login rate limit (10/min per IP). Wait a minute, or raise `ALAALA_LOGIN_RATE_LIMIT_PER_MINUTE` for testing. |
| You are signed out when opening a new tab | Intentional: the session token is kept in `sessionStorage` (per tab) to limit exposure on shared computers. |
| `PermissionError` / locked `alaala.db` on Windows | Stop the backend before running `scripts/reset_demo.py`. |
| Letter never appears | Letters follow the policy's `release … when date >= …`. Use the admin console to simulate a date. |
| Entries can’t be added after the tamper demo | Expected: appending to a tampered chain is refused. Run `python scripts/reset_demo.py`. |

## Project layout

```
Alaala/
├── backend/            FastAPI app, domain model, Prolog rules, migrations, tests
├── frontend/           React + TypeScript app, Vitest and Playwright tests
├── docs/               Design report, architecture, EBNF, Prolog rules, test evidence, defense guide …
├── scripts/            Setup, dev, test, environment check, evidence generators
└── .env.example
```

## Licence

MIT — see `LICENSE`. All demonstration data is fictional.
