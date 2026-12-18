# Development Checklist

Persistent progress record. Update it as work continues so architectural decisions are not lost.

## Phases

- [x] 1 Environment & initialization — Git repo, monorepo layout, env template, scripts, SWI-Prolog verified
- [x] 2 Domain model — Owner, Entry/TextEntry/LetterEntry, Beneficiary, Trustee, Vault, Protocol, Grant
- [x] 3 Functional processing — normalize, extract, correct, diff, hash chain, verification reports
- [x] 4 Writing modes — ABC + Verbatim/LightFix/Review + factory
- [x] 5 Prolog engine — rules, queries, plunit tests, subprocess bridge, fail closed
- [x] 6 Policy language — EBNF, lexer, recursive-descent parser, AST, interpreter, compiler, atomic activation
- [x] 7 AI system — provider abstraction (mock + OpenAI-compatible), tools, system prompt, citation validation
- [x] 8 Database & API — SQLAlchemy schema, Alembic migration with append-only triggers, services, FastAPI routes
- [x] 9 Frontend — all required pages, responsive layout, design system
- [x] 10 Integration & testing — six scenarios (pytest + Playwright), security tests
- [x] 11 Documentation — all required documents, generated evidence
- [x] 12 Final acceptance — `COMPLIANCE_REPORT.md`
- [ ] Team: names, sign-offs, AI-use verification, Linear workspace, instructor disclosure
- [ ] Team: run setup on Windows/macOS machines
- [ ] Optional: real-model run of the six scenarios

## Architectural decisions (keep these stable)

| # | Decision | Reason | Affects paradigm |
|---|---|---|---|
| 1 | SWI-Prolog called as a subprocess per query | isolation per request, no native binding, Windows-friendly | Logic (keeps decisions in Prolog) |
| 2 | Prolog receives metadata only | content never needed to decide | Logic / security |
| 3 | Letters governed only by `release/3`; release = verbatim grant | instructor scenario 4; avoid leaking sealed letters | Logic, DSL semantics |
| 4 | Denial blocks its level and higher | lets owners hide content while allowing existence | Logic, DSL semantics |
| 5 | Policy facts stored per version and consulted directly | single source of truth; no Python copy of the rules | DSL → Logic |
| 6 | AI gets opaque per-question refs; server rebuilds citations | prevents fabricated ids/dates | Scripting |
| 7 | No permitted entries ⇒ neutral response without calling the model | strongest “never reaches the AI” guarantee | Scripting |
| 8 | Append-only enforced at API, domain, ORM and DB triggers | defence in depth | OOP / FP |
| 9 | Session token in `sessionStorage` | cleared when the tab closes | — |
| 10 | Simulated clock & admin console only when `ALAALA_ALLOW_SIMULATION=true` | demonstrate 2040 releases and custody rules | — |

## Next steps (if development continues)

1. Team verification items above.
2. Real-model evaluation with an adversarial question set; record separately from mock results.
3. HttpOnly cookie sessions with CSRF protection.
4. PostgreSQL trigger DDL in a new Alembic revision if the database is switched.
5. Optional features only after instructor approval.
