# System Architecture

## 1. Overview

```mermaid
flowchart LR
  subgraph Browser
    FE[React + TypeScript SPA<br/>owner app · beneficiary portal · admin console]
  end
  subgraph Backend [FastAPI backend]
    API[REST API + Pydantic schemas<br/>app/api]
    AUTH[JWT auth · roles · rate limit<br/>app/security]
    SVC[Services<br/>vault · policy · authorization]
    DOM[Domain model — OOP<br/>app/domain]
    FP[Functional pipeline + hash chain<br/>app/functional]
    WM[Writing modes — OOP<br/>app/writing_modes]
    PL[Policy language<br/>lexer · parser · interpreter · compiler]
    AI[AI orchestration — scripting<br/>prompts · tools · providers]
  end
  PROLOG[(SWI-Prolog<br/>rules/access.pl)]
  DB[(SQLite via SQLAlchemy<br/>Alembic migrations)]
  LLM[[LLM provider<br/>mock or OpenAI-compatible]]

  FE -- HTTPS JSON, Bearer token --> API
  API --> AUTH --> SVC
  SVC --> DOM & FP & WM & PL
  SVC -- facts + query --> PROLOG
  SVC --> DB
  API --> AI
  AI -- tools only --> SVC
  AI -- authorized context only --> LLM
```

## 2. Component boundaries

| Component | Package | Depends on | Must not depend on |
|---|---|---|---|
| 1 Diary model (OOP) | `app/domain` | `app/functional` (pure helpers), exceptions | database, FastAPI |
| 2 Entry processing (FP) | `app/functional` | standard library only | anything with side effects |
| 3 Writing modes (OOP) | `app/writing_modes` | `app/functional` | database |
| 4 Access rules (Prolog) | `backend/prolog/rules/access.pl` | facts supplied at query time | Python decisions |
| 5 Policy language | `app/policy_language` | domain `Protocol`/`Grant` for IR | database (activation is in `services/policy_service.py`) |
| 6 Grounded AI | `app/ai` | `services/authorization_service`, `ToolBox` | direct DB queries outside the ToolBox, policy writes |

The six components are separate packages with their own tests (`backend/tests/unit/test_*`,
`backend/tests/integration/*`, `backend/prolog/tests/access_tests.pl`).

## 3. Data flow — writing an entry

```mermaid
sequenceDiagram
  participant O as Owner (browser)
  participant API as POST /api/entries
  participant VS as vault_service
  participant WM as WritingMode (polymorphic)
  participant FP as functional pipeline
  participant V as Vault (domain)
  participant DB as SQLite
  O->>API: title, content, date, tags, mode
  API->>VS: create_entry()
  VS->>DB: load rows, verify hash chain (refuse if tampered)
  VS->>WM: get_writing_mode(mode).apply(content)
  WM-->>VS: WritingResult(original, processed, diff, suggestions)
  VS->>FP: extract(normalize(content), known_names)
  VS->>V: vault.append(Entry)  — computes sequence, previous_hash, SHA-256
  V-->>VS: sealed Entry
  VS->>DB: INSERT diary_entries + tags/names/topics, update vault head, audit event
```

## 4. Authorization flow (the security boundary)

```mermaid
sequenceDiagram
  participant B as Beneficiary
  participant API as POST /api/assistant/ask
  participant AZ as authorization_service
  participant P as SWI-Prolog
  participant TB as ToolBox
  participant M as Model
  B->>API: question + Bearer token
  API->>API: identity: JWT → user → active beneficiary
  API->>AZ: access_map(beneficiary, today)
  AZ->>AZ: build facts: compiled policy + entry METADATA + integrity_ok
  AZ->>P: q_access_map(maria, date(...))
  P-->>AZ: entry_id → max level (only permitted entries)
  alt nothing permitted
    API-->>B: neutral response (model never called)
  else some permitted
    API->>TB: ToolBox(access map)
    loop up to 6 steps
      M->>TB: tool call (opaque refs only)
      TB->>P: re-check level for content tools
      TB-->>M: summary / verbatim / count — permitted level only
    end
    M-->>API: final text with [ref-N]
    API->>API: citation validation; no content supplied ⇒ neutral
    API-->>B: answer + server-built citations + verbatim quotes
  end
```

Key properties:

* Prolog receives **metadata only** (ids, type, date, title, tags, mentioned names, topics, integrity flag).
* Rows that are not in the access map are never loaded for AI use (`ToolBox._rows` filters by permitted ids).
* The model never sees internal ids; it gets per-question references (`ref-1`…).
* Any Prolog failure raises `AuthorizationUnavailable` → HTTP 503 → deny.

## 5. Database relationships

```mermaid
erDiagram
  users ||--o| owners : "is"
  users ||--o| beneficiaries : "logs in as"
  owners ||--o{ beneficiaries : registers
  owners ||--o| trustees : appoints
  owners ||--o{ diary_entries : writes
  entry_types ||--o{ diary_entries : types
  diary_entries ||--o{ entry_tags : has
  diary_entries ||--o{ entry_names : mentions
  diary_entries ||--o{ entry_topics : about
  diary_entries |o--o| diary_entries : "supersedes (correction)"
  owners ||--|| vault_records : "trusted chain head"
  owners ||--|| policy_programs : has
  policy_programs ||--o{ policy_versions : versions
  policy_versions ||--o{ protocols : declares
  protocols ||--o{ permission_grants : allows
  protocols ||--o{ explicit_denials : denies
  policy_versions ||--o{ letter_releases : releases
  policy_versions ||--o| custody_rules : custody
  owners ||--o{ custody_transfers : records
  owners ||--o{ audit_events : logs
  users ||--o{ ai_sessions : asks
  ai_sessions ||--o{ ai_messages : contains
```

Table responsibilities (schema in `backend/app/database/models.py`, migration `backend/migrations/versions/0001_initial_schema.py`):

| Table | Responsibility |
|---|---|
| `users` | Authentication only (email, bcrypt hash, role). No diary content. |
| `owners`, `beneficiaries`, `trustees` | People and their status (alive/deceased, active/revoked, unavailable_since). |
| `entry_types` | Reference data: `text`, `letter`. |
| `diary_entries` | Immutable entry versions: original + processed text, mode, diff, sequence, previous/entry hash, `supersedes_id`. |
| `entry_tags`, `entry_names`, `entry_topics` | Normalised metadata used to generate Prolog facts. |
| `vault_records` | Trusted head hash per owner + last verification result. |
| `policy_programs`, `policy_versions` | Policy history: source, AST, **compiled Prolog facts**, status, frozen flag. |
| `protocols`, `permission_grants`, `explicit_denials`, `letter_releases`, `custody_rules` | Normalised view of each version for the UI (Prolog uses `compiled_facts`). |
| `custody_transfers` | Recorded custodian changes decided by Prolog. |
| `audit_events` | Security log; content-bearing keys are rejected by `services/common.audit`. |
| `ai_sessions`, `ai_messages` | Beneficiary question history (answers only contain authorized text). |
| `system_settings` | Simulated date for demonstrations. |

## 6. Security boundaries

| Boundary | Enforcement |
|---|---|
| Authentication | bcrypt (cost 12); HS256 JWT with expiry; role re-checked against the database on every request; revoked beneficiaries rejected. |
| Role separation | FastAPI dependencies `require_owner`, `require_beneficiary`, `require_admin`. Hidden buttons are never relied on. |
| Access decisions | SWI-Prolog only (`authorization_service` → `PrologEngine`). Fail closed on any error. |
| Direct retrieval | `/api/portal/entries/{id}` asks Prolog; denied and non-existent ids return the identical 404 body. |
| AI | ToolBox bound to the Prolog access map; per-question references; content tools re-check Prolog; no admin/policy tools; citation validation. |
| Append-only | No update API; domain `Vault` has no update/delete; ORM `before_update/delete` guard; SQLite triggers. |
| Integrity | Hash chain verified before every append and before building Prolog facts; tampered entries get no `integrity_ok/1` fact. |
| Policy freeze | Owner status check, Prolog `may_modify_policy/1`, SQLite trigger on frozen versions. |
| Transport/browser | CORS restricted to configured origins; `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Cache-Control: no-store`. |
| Errors | Public messages only; stack traces stay in server logs. |
| Rate limits | In-memory sliding window on sign-in, registration and assistant questions. |

### PostgreSQL note

`install_append_only_triggers` only installs SQLite triggers. For PostgreSQL the equivalent is
`CREATE RULE`/`BEFORE UPDATE OR DELETE` trigger functions that `RAISE EXCEPTION`; the ORM guard keeps working
unchanged. Change `ALAALA_DATABASE_URL` and add the trigger DDL in a new Alembic revision.

## 7. Deployment view (development)

| Process | Port | Command |
|---|---|---|
| FastAPI (Uvicorn) | 8000 | `uvicorn app.main:app --reload` |
| Vite dev server | 5173 | `npm run dev` |
| SWI-Prolog | — | started per query by the backend (`swipl` subprocess) |
