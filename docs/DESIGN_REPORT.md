# Design Report — Alaala: My Personal AI Diary

CS 413 – Programming Languages · Final Project

## 1. The project

Alaala preserves a person's diary entries, letters and instructions, and lets registered beneficiaries ask about
those memories within limits the owner wrote down. The application is deliberately built so that each important
responsibility is implemented in the programming paradigm that fits it best:

| # | Component | Paradigm | Language / tool |
|---|---|---|---|
| 1 | Diary model | Object-oriented | Python classes |
| 2 | Entry processing | Functional | Python pure functions + frozen dataclasses |
| 3 | Writing modes | Object-oriented (polymorphism) | Python ABC + strategy classes |
| 4 | Access rules | Logic programming | SWI-Prolog |
| 5 | Legacy policy language | Language design | Python lexer, recursive-descent parser, interpreter, compiler → Prolog |
| 6 | Grounded AI Q&A | Scripting | Python orchestration of a model through restricted tools |

## 2. Component 1 — Diary model (OOP)

**Why OOP.** A diary is a set of long-lived things with identity and rules about how they may change: an owner, entries
of different kinds, beneficiaries, a vault. Objects let each rule live next to the data it protects.

**Implementation** (`app/domain/`):

* **Abstraction** — `Entry` and `Person` are abstract base classes; `Selector` abstracts policy targets.
* **Encapsulation** — entry state is stored in name-mangled private slots exposed through read-only properties; after
  construction `__setattr__`/`__delattr__` raise `AppendOnlyViolation`, so even `entry.original_content = …` fails.
  `__repr__` never prints content (no leaks into logs).
* **Inheritance** — `TextEntry` and `LetterEntry` reuse identity, validation, hashing, versioning (`revise`) and
  `sealed_copy` from `Entry`; `LetterEntry` adds a recipient. `Owner`, `Beneficiary`, `Trustee` inherit from `Person`.
* **Polymorphism** — `render(level)`, `summary()`, `describe()`, `prolog_type`, and `to_prolog()` on selectors and
  grants behave per subtype; callers never switch on the class.
* `Vault` is the aggregate root: `append` computes sequence/previous hash/SHA-256, `update`/`delete` raise,
  `history` and `current_entries` expose versions. `Protocol`/`Grant`/`ReleaseGrant` represent the policy and know
  how to express themselves as Prolog terms — they **represent** permissions but never decide them.

Persistence is separate (`services/vault_service.py`, SQLAlchemy models), so the domain has no database code.

## 3. Component 2 — Entry processing (functional)

**Why FP.** Processing a diary entry is a transformation: text in, derived text and metadata out. Pure functions
make the guarantee “the original is never modified” structural rather than a matter of discipline, and make every
stage testable and deterministic.

**Implementation** (`app/functional/pipeline.py`, `hashing.py`): `normalize`, `extract` (`extract_names`,
`extract_topics`), `correct` (a `compose` of six small `str → str` rules), `diff` (word-level, lossless — proven by
`apply_diff`) and `process`, which composes them and returns a frozen `ProcessedEntry` that still carries the
original. Configuration is immutable (`MappingProxyType`, `frozenset`, tuples). `with_tags` shows an immutable
update returning a new value. The corrector is injected (higher-order), so writing modes reuse the same pipeline.

**Append-only + hash chain.** Corrections are new rows with `supersedes_id`; there is no update endpoint, the ORM
blocks UPDATE/DELETE on entries, and SQLite triggers reject them. Each record's SHA-256 covers a canonical JSON
serialisation (sorted keys, NFC strings, sorted tags) of its fields including `previous_hash`. `verify_chain`
returns an immutable `ChainReport` (tampered records, broken links, head match); `assert_chain_valid` raises
`TamperDetected`.

**Limitations.** Hash chaining detects changes relative to a trusted head. Someone with full database write access
could rewrite every row *and* the stored head; detecting that requires anchoring the head outside the database
(e.g. printed or emailed periodically) or digital signatures. Name extraction is heuristic (gazetteer + capitalised
words) and can miss lower-case names or include capitalised non-names; it never invents names not in the text.

## 4. Component 3 — Writing modes (OOP)

**Why OOP.** Three interchangeable behaviours behind one interface is the textbook Strategy pattern.

`WritingMode` (ABC) implements the template method `apply(original)` and declares `transform`; `Verbatim`,
`LightFix`, and `Review` override it (Review also overrides `suggest` to explain each change). `get_writing_mode(code)`
is the factory used for polymorphic selection; the owner's default comes from Settings or the policy's
`default writing mode:` statement. Every mode returns a new frozen `WritingResult` with the untouched original, the
processed text, a diff and suggestions. The modes are rule-based and need no external service; if an AI-backed mode
were added it would plug into the same interface and failures would fall back to storing the original.

## 5. Component 4 — Access rules (logic programming)

**Why Prolog.** Access control is a set of declarative facts and rules (“Maria may read summaries of entries tagged
family unless …”). Prolog states those rules directly, answers queries by proof search, and makes properties such as
*deny by default* fall out of the semantics: if no proof exists, the answer is no.

Details are in `docs/PROLOG_RULES.md`. Key decisions:

* Deny beats allow is expressed as a negated condition inside the single `permitted/4` rule, so ordering cannot
  matter.
* Permission levels are ranked; higher grants imply lower levels; denials block their level and above.
* Letters are governed only by `release/3`; a letter is sealed for everyone before its date. The release statement
  itself is the verbatim grant (instructor scenario 4).
* Tampered entries never receive `integrity_ok/1` and are therefore never permitted.
* `may_modify_policy/1` and `custodian/2` are also decided in Prolog.
* Integration by subprocess per query (isolation, portability); any failure fails closed.

## 6. Component 5 — Legacy policy language (language design)

**Why a DSL.** The owner is not a programmer. A small, English-like language is easier to read back years later
than a form full of checkboxes, can be versioned as text, and can be precisely specified (EBNF) and checked.

**Why recursive descent.** The grammar is small and LL(1) — every statement starts with a distinct keyword — so a
hand-written recursive-descent parser maps one method to one non-terminal, gives precise “Expected X but found Y
(line, column)” errors, and is easy for every team member to explain. A parser generator would add a dependency
and hide the structure the course asks us to demonstrate.

Pipeline: lexer (keywords, identifiers, strings, dates, integers, operators, Python-style INDENT/DEDENT, comments,
precise errors) → parser (AST of frozen nodes) → interpreter (semantic checks against registered beneficiaries,
real dates, writing modes; builds domain objects) → compiler (Prolog facts with safe quoting). Activation is
atomic: nothing is written unless the whole program compiles. Full specification: `docs/LEGACY_POLICY_EBNF.md`.

## 7. Component 6 — Grounded AI (scripting)

**Why scripting.** The assistant is glue: it sequences identity, Prolog, retrieval, a model and validation. A Python
orchestration script that drives a model through a narrow tool interface is the natural fit, and keeps the model
replaceable.

The three parts are separate: **model** (`providers/` — mock or OpenAI-compatible, configured by environment),
**tools** (`tools/toolbox.py` — six functions bound to the Prolog access map, opaque references, per-call Prolog
re-checks) and **instructions** (`prompts/system_prompt.py`). Authorization happens before retrieval; without any
permission the model is not called at all. Citations are validated and rebuilt by the server. See
`docs/AI_DESIGN.md`.

## 8. Cross-cutting decisions

| Decision | Reason |
|---|---|
| FastAPI + Pydantic | typed request validation at the boundary and automatic OpenAPI docs |
| SQLAlchemy + Alembic, SQLite | zero-install development; migrations keep the schema reproducible; PostgreSQL later by URL |
| Defence in depth for append-only and freeze | API (no update route) + domain (`Vault`) + ORM guard + DB triggers + Prolog (`may_modify_policy`) |
| bcrypt + short-lived JWT in `sessionStorage` | standard password storage; token cleared when the tab closes |
| Neutral response everywhere | a denied question, a non-existent topic and “no protocol” are indistinguishable |
| Simulated clock (admin only) | lets the defense show 2040 letter releases and the 90-day custody rule |
| Typed exceptions | `AccessDenied`, `AmbiguousName`, `TamperDetected`, `PolicySyntaxError` (+ `PolicySemanticError`, `AuthorizationUnavailable`, `PolicyFrozen`, `AIProviderError`), each with a safe public message |

## 9. Limitations

* The death trigger is an administrative simulation, not proof of death and not legally meaningful.
* Hash chaining is tamper-evident, not tamper-proof (see §3).
* The deterministic summariser is simple; the real LLM provider has not been evaluated against a live model here.
* Rate limiting is in-memory per process (fine for one Uvicorn worker; use Redis or a gateway for more).
* Each Prolog query starts a process (~40–80 ms). Acceptable for a diary; a long-running Prolog server or PySwip
  pool would be faster at scale.
* Name extraction and keyword search are heuristic; they may miss things (they fail towards *not* matching).
* The frontend keeps the token in `sessionStorage`; an HttpOnly cookie with CSRF protection would be stronger.

## 10. Possible improvements

Off-site anchoring or signing of the chain head; Shamir secret sharing of a vault key among trustees (optional
feature in the handout); encrypted-at-rest entry content; a dead-man's-switch check-in; group-based permissions in
the policy language (`group family: maria, adam_jr`); a timeline view; voice entries with transcripts; evaluation of
a real LLM with an adversarial prompt-injection test set.
