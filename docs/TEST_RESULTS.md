# Test Results

Recorded on 2026-12-18 (production upgrade) in the build environment (Ubuntu 24.04, Python 3.13, Node 22,
SWI-Prolog 9.0.4, PostgreSQL 16).
These are the actual outputs of the commands shown. Re-run them on your own machine before the defense and
replace this file with your results.

## 1. Prolog access rules — plunit (real SWI-Prolog)

```
$ cd backend && swipl -g "consult('prolog/tests/access_tests.pl'), run_tests" -t halt
% PL-Unit: access .................. passed 0.005 sec
% PL-Unit: freeze_and_custody ......... passed 0.001 sec
% All 27 tests passed
```

## 2. Backend — pytest (real SWI-Prolog, mock AI provider)

```
$ cd backend && python -m pytest -q
128 passed in 29.60s

$ ALAALA_TEST_POSTGRES_URL=postgresql+psycopg://…/postgres python -m pytest -q     # same suite on PostgreSQL 16
128 passed in 32.41s
```

| Suite | File | Tests | Result |
|---|---|---|---|
| OOP diary model | tests/unit/test_diary_model_oop.py | 11 | passed |
| Functional pipeline + hash chain | tests/unit/test_functional_pipeline.py | 14 | passed |
| Writing modes | tests/unit/test_writing_modes.py | 6 | passed |
| Policy language | tests/unit/test_policy_language.py | 34 | passed |
| Prolog engine (real swipl) | tests/integration/test_prolog_engine.py | 11 | passed |
| AI tools/citations + owner API | tests/integration/test_ai_and_api.py | 17 | passed |
| Security | tests/security/test_security.py | 14 | passed |
| Six instructor scenarios | tests/end_to_end/test_instructor_scenarios.py | 7 | passed |
| Production features (Claude provider vs simulated API, summaries guard, follow-ups, history re-authorisation, accounts, bootstrap) | tests/integration/test_production_features.py | 14 | passed |
| **Total** | | **128** | **128 passed (SQLite) · 128 passed (PostgreSQL)** |

Authorization in these tests is never mocked: every access decision runs `swipl`. The AI provider is the
deterministic mock (or scripted adversarial fakes in `test_ai_and_api.py`). **No test calls the live Anthropic API**; the Claude provider is tested against a simulated Anthropic endpoint.

## 3. Frontend — Vitest + React Testing Library

```
$ cd frontend && npm test
 Test Files  1 passed (1)
      Tests  8 passed (8)
```

Type-check and production build: `npx tsc -b && npm run build` → built in 420ms.

## 4. Browser — Playwright (desktop 1366×860 and Pixel 7 mobile)

Backend started with fresh demo data and `ALAALA_LOGIN_RATE_LIMIT_PER_MINUTE=200`; frontend served by `vite preview`;
Chrome supplied via `PW_CHROME_PATH`.

```
$ cd frontend && npm run test:e2e
  ✓   1 [desktop] › e2e/scenarios.spec.ts:45:1 › scenario 1 — existence only (1.8s)
  ✓   2 [desktop] › e2e/scenarios.spec.ts:53:1 › scenario 2 — family summary with date citations (1.8s)
  ✓   3 [desktop] › e2e/scenarios.spec.ts:62:1 › scenario 3 — unreleased letter is denied (1.6s)
  ✓   4 [desktop] › e2e/scenarios.spec.ts:70:1 › scenario 4 — released letter shown verbatim (2.1s)
  ✓   5 [desktop] › e2e/scenarios.spec.ts:78:1 › scenario 5 — restricted business topic (2.1s)
  ✓   6 [desktop] › e2e/scenarios.spec.ts:85:1 › scenario 6 — no protocol (2.0s)
  ✓   7 [mobile] › e2e/scenarios.spec.ts:45:1 › scenario 1 — existence only (1.9s)
  ✓   8 [mobile] › e2e/scenarios.spec.ts:53:1 › scenario 2 — family summary with date citations (1.7s)
  ✓   9 [mobile] › e2e/scenarios.spec.ts:62:1 › scenario 3 — unreleased letter is denied (1.6s)
  ✓  10 [mobile] › e2e/scenarios.spec.ts:70:1 › scenario 4 — released letter shown verbatim (1.6s)
  ✓  11 [mobile] › e2e/scenarios.spec.ts:78:1 › scenario 5 — restricted business topic (1.6s)
  ✓  12 [mobile] › e2e/scenarios.spec.ts:85:1 › scenario 6 — no protocol (2.1s)
  12 passed (23.5s)
```

## 5. Generated evidence

* `python scripts/generate_access_table.py` → `docs/ACCESS_TEST_TABLE.md`: 20 / 20 PASS (real Prolog).
* `python scripts/generate_parser_report.py` → `docs/PARSER_TESTS.md`: all valid cases parsed, all invalid cases rejected with line/column.
* `alembic check` → "No new upgrade operations detected." (ORM schema = migration).

## 6. Manual checks

* All owner, beneficiary and landing screens were rendered headlessly at 1366×860 and 390×844; no page had
  horizontal overflow (`document.scrollWidth <= innerWidth`).
* Production start-up simulated: `ALAALA_ENV=production`, PostgreSQL, `python -m app.cli bootstrap`, Uvicorn with
  proxy headers — admin created once, demo vault loaded once (refused without `ALAALA_DEMO_PASSWORD`), CORS allowed
  the configured and Vercel-preview origins and blocked others, rate limits applied per client behind a proxy.
* Not performed: Docker image build (registry blocked here), real Render/Vercel deployment, live Anthropic API,
  Windows/macOS setup, screen-reader testing.
