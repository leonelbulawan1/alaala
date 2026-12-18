# Defense Guide

Every team member should be able to explain the whole system. Each topic has a **simple explanation** (for
anyone), a **technical explanation** (for the panel) and **where to point** in the code.

## Before the defense (10 minutes)

```bash
python scripts/check_environment.py          # everything OK?
python scripts/reset_demo.py                 # fresh fictional data
bash scripts/test.sh                         # Prolog + pytest + Vitest (Windows: scripts\test.ps1)
bash scripts/dev.sh                          # http://localhost:5173  (Windows: scripts\dev.ps1)
```

Keep three browser windows (or private windows) open: **owner**, **Maria**, **admin**. Each tab has its own session.

---

## 1. Why object-oriented programming?

**Simple.** A diary is made of real things — an owner, entries, letters, beneficiaries, a vault. Each object protects
its own data: an entry cannot be edited once written.

**Technical.** `Entry` is an abstract base class with private slots and read-only properties; assignment after
construction raises `AppendOnlyViolation` (encapsulation). `TextEntry`/`LetterEntry` inherit identity, hashing and
versioning (inheritance) and override `render`, `summary`, `describe`, `prolog_type` (polymorphism). Writing modes are
a Strategy hierarchy behind `WritingMode.apply` (template method + factory).

**Point to:** `backend/app/domain/entries/entry.py`, `domain/vault/vault.py`, `writing_modes/modes.py`;
tests `tests/unit/test_diary_model_oop.py`, `test_writing_modes.py`.

## 2. Why functional programming?

**Simple.** Processing an entry is like a recipe: each step takes text and returns new text. Nothing is changed in
place, so the original is always safe.

**Technical.** `normalize`, `extract`, `correct`, `diff` are pure functions over immutable data (frozen dataclasses,
tuples, `MappingProxyType`). `correct` is a `compose` of small rules; `process` injects the corrector (higher-order).
Same input ⇒ same output (tested). `diff` is lossless (`apply_diff`).

**Point to:** `backend/app/functional/pipeline.py`; `tests/unit/test_functional_pipeline.py::test_immutability`.

## 3. Why Prolog?

**Simple.** Access rules are like the owner's house rules. Prolog lets us write the rules almost exactly as the owner
means them, and if it cannot *prove* someone is allowed, the answer is no.

**Technical.** Facts (compiled policy + database metadata) and rules (`permitted/4`, `grants/4`, `denied/3`,
`sealed/2`, `custodian/2`, `may_modify_policy/1`). Deny by default is the closed-world assumption; deny beats allow
is `\+ denied(…)` inside `permitted/4`. Python only orchestrates; on any Prolog failure it denies.

**Demo.** Owner → Beneficiaries → *Preview access* for Maria and Jose (Prolog decides live). In a terminal:
`cd backend && swipl -g "consult('prolog/tests/access_tests.pl'), run_tests" -t halt`.

**Point to:** `backend/prolog/rules/access.pl`, `docs/PROLOG_RULES.md`, `docs/ACCESS_TEST_TABLE.md`.

## 4. How does the custom policy language work?

**Simple.** The owner writes instructions in near-English. Alaala reads them like a compiler reads code and turns
them into Prolog rules. A mistake is pointed out by line and column and is never half-applied.

**Technical.** Lexer → tokens with positions and INDENT/DEDENT → recursive-descent parser → AST → interpreter
(semantic checks: registered beneficiaries, real dates, modes) → compiler → Prolog facts stored with the policy
version and consulted by the engine. Activation is one transaction after successful compilation.

**Demo.** Owner → Legacy policy. Delete the `:` after `protocol maria` → *Validate* → “Line 1, column 15: Expected ':'
…”, the gutter highlights line 1. Undo → *Validate* → show *Parsed statements*, *Prolog facts*, *Syntax tree*.
Add `  may not read summary of entries tagged "celebration"` inside Maria's protocol → *Activate* → version 2 →
Beneficiaries → Preview Maria: the graduation entry drops to *Existence only* (deny beats allow).

**Point to:** `backend/app/policy_language/`, `docs/LEGACY_POLICY_EBNF.md`, `docs/PARSER_TESTS.md`.

## 5. Why a recursive-descent parser?

**Simple.** Each grammar rule becomes one function that reads the words it expects, so the code mirrors the grammar.

**Technical.** The grammar is LL(1) (distinct leading keywords), so one-token look-ahead suffices, no backtracking.
One method per non-terminal (`parse_protocol`, `parse_rule_line`, `parse_permission`, `parse_selector`,
`parse_release`, `parse_custody`, `parse_default_mode`). Errors name the expected and found tokens with position.
No string matching or regex parsing of statements.

## 6. How does the AI get only authorized information?

**Simple.** Before the assistant sees anything, Prolog decides what the person may know. The assistant can only ask
for those entries, at that level, through a few safe tools. If nothing is allowed, the assistant isn't even asked.

**Technical.** `assistant.ask`: JWT identity → `access_map` (Prolog) → empty ⇒ neutral without calling the model →
`ToolBox` bound to the map with opaque `ref-N` references → content tools re-check Prolog → citation validation
rebuilds citations server-side; fabricated or missing citations ⇒ “unverified”; no supplied content ⇒ neutral.

**Demo.** The six scenarios below. Point out the yellow “mock” banner: the mock is not a language model; the
authorization and citations are real.

**Point to:** `backend/app/ai/`, `docs/AI_DESIGN.md`, `tests/end_to_end/test_instructor_scenarios.py` (the
`SpyProvider` proves restricted text never reached the model).

## 7. Why immutable entries and hash chaining?

**Simple.** A diary that someone could quietly edit after the writer died would be worthless. We never overwrite,
and every entry carries a fingerprint of itself and of the one before it, so any change shows up.

**Technical.** Append-only at five layers (no route, `Vault`, entry object, ORM guard, SQLite triggers). SHA-256 over
canonical JSON including `previous_hash`; verification reports tampered records, broken links and head mismatch;
tampered entries get no `integrity_ok/1` fact so Prolog never releases them. Limitation: full-DB attackers can
rebuild the chain; mitigation is anchoring the head elsewhere.

**Demo.** Admin → Tamper demonstration → position 1 → *Alter record*. Owner → Vault & integrity → *Verify now* →
red record #1, security event logged. Maria → “What did he write about family?” → neutral (withheld). Then
`python scripts/reset_demo.py`.

## 8. How are conflicting permissions resolved?

**Simple.** “No” always wins over “yes”, and if the owner said nothing, the answer is “no”.

**Technical.** `permitted(B,E,L,T) :- … once(grants(B,E,L,T)), \+ denied(B,E,L), \+ sealed(E,T).` A denial at level D
blocks D and above; lower levels remain. The interpreter warns when the same rule is both allowed and denied.

## 9. How does policy freezing work?

**Simple.** When the owner passes away (simulated by the administrator), their instructions are locked exactly as
they left them. Nobody — not beneficiaries, not the app — can change them.

**Technical.** `trigger_death` sets `owner.status = deceased` and `policy_versions.frozen = true` on the active
version. Activation checks the owner status, then asks Prolog `may_modify_policy/1` (fails when deceased or frozen),
and a SQLite trigger rejects any update to a frozen row. Access continues using the frozen version's facts.

**Demo.** Admin → Record a death (type CONFIRM DEATH TRIGGER) → Owner → Legacy policy shows *Frozen*, the editor is
read-only, *Activate* is gone; the API returns 409 `policy_frozen`. Maria still gets her family summaries.
Then custody: Admin → simulated date **2041-04-01**, trustee unavailable since **2041-01-01** → Prolog custodian
becomes `adam_jr`; sign in as Adam Jr. → Overview shows the custody panel (integrity only, no memories).

## 10. How was AI-assisted code verified?

**Simple.** AI helped write the code; people must check it. We kept a log of what the AI produced and every
claim is backed by tests that actually run.

**Technical.** `docs/AI_USE_LOG.md` lists each AI-generated part, what changed and what was rejected. Verification
evidence: 27 plunit tests, 128 pytest tests (real SWI-Prolog), Vitest component tests, 12 Playwright browser runs of
the scenarios (desktop + mobile), generated `ACCESS_TEST_TABLE.md` and `PARSER_TESTS.md`. **Each team member must
re-run these and personally review the code before signing the “verified by” column** — the log does not claim
human verification that has not happened.

---

## The six instructor scenarios — live script

| # | Setup (admin console) | Sign in as | Ask | Expected |
|---|---|---|---|---|
| 1 | date 2026-12-18 (or real date) | Maria | Did he ever write about me? | “Yes. There are 3 diary entries that mention you…” — count only |
| 2 | same | Maria | What did he write about family? | two summaries, citations 14 Jun 2015 and 25 Dec 2016 |
| 3 | date **2040-04-30** | Maria | Show me the letter to my daughter. | “There is no record I can share about that.” |
| 4 | date **2040-05-01** | Maria | Show me the letter to my daughter. | the letter verbatim, dated 1 May 2020; also under *Letters* |
| 5 | real date | Maria | What did he think about his business? | neutral response |
| 6 | real date | Jose | any question | the same neutral response |

Why 3 entries in scenario 1: “Maria's graduation”, “Christmas at Lola's house” and “Long drive to Sorsogon City”
mention Maria. The letter also mentions her, but letters are governed only by release statements and it is sealed.

Why scenario 5 is safe even though “Long drive…” talks about the store: Maria has *existence* access to that entry
only, so its text is never searched or sent to the model.

## Likely panel questions

* *Isn't the mock cheating?* — It replaces only the language model. Identity, Prolog, retrieval, tools and citation
  validation are the real code paths; set `ALAALA_AI_PROVIDER=openai_compatible` to use a real model.
* *What if Prolog crashes?* — `AuthorizationUnavailable` → 503 → deny. Shown by `test_missing_prolog_runtime_fails_closed`.
* *Can a beneficiary call the API directly?* — Every route checks the role and asks Prolog; denied and missing
  entries return the identical 404 (`test_direct_record_retrieval_attempts`).
* *Why not PySwip?* — See `docs/PROLOG_RULES.md` §4: isolation per request and no native-binding issues on Windows.
* *Why can't you just UPDATE a row?* — Try it: `sqlite3 backend/alaala.db "update diary_entries set title='x'"` →
  `diary_entries is append-only`.

---

## 11. New: Access map with time travel

**Simple.** One screen shows every beneficiary × every entry, coloured by what Prolog allows. Pick any date — the
letter for Maria stays sealed on 30 April 2040 and opens on 1 May 2040. Click a cell to see the proof.

**Technical.** `GET /api/authorization/matrix?on=YYYY-MM-DD` runs ONE Prolog query, `q_access_matrix/1`, that
enumerates `beneficiary(B)` × `max_level(B, E, Today, L)`. `Today` is just a parameter of `permitted/4`, so temporal
reasoning needs no special code. The preview date never changes real access (`test_time_travel_is_preview_only`).
Milestone chips come from the active policy's `release/3` dates and the custody rule.

**Demo.** Owner → Access map → click *2040-05-01 · "To my daughter" opens for maria* → Maria's letter cell turns
*Full* → click it → proof shows *Letter release ✓, Policy line 5*. Click *Day before* → the same proof flips to *No*.

**Point to:** `backend/prolog/queries/queries.pl` (`q_access_matrix`), `backend/app/api/owner.py` (`access_matrix`),
`frontend/src/pages/owner/AccessMap.tsx`.

## 12. New: Policy impact analysis ("what-if")

**Simple.** Before activating a new policy, the owner presses *Preview impact* and sees exactly who gains or loses
access to which entry. Nothing is activated.

**Technical.** `POST /api/policies/impact` compiles the draft (lexer → parser → interpreter → compiler), swaps the
draft facts into a copy of the knowledge base (`draft_knowledge_base`, an immutable `dataclasses.replace`), asks
Prolog for both matrices and diffs them. Compile-time errors stop it with line/column like *Validate*.

**Demo.** Legacy policy → add `  may not read summary of entries tagged "celebration"` under Maria → *Preview
impact* → "Maria Santos · Maria's graduation · Summary → Existence only" (deny beats allow, before activation).

## 13. New: Static analysis pass (compiler warnings)

**Simple.** Like a real compiler, the policy language now warns about rules that are legal but probably mistakes.

**Technical.** `backend/app/policy_language/analysis.py` — a pure pass over the immutable AST after interpretation.
Codes: **W001** duplicate rule · **W002** redundant grant (a higher or wider grant already covers it) · **W003** grant
overridden by a denial (fully or partly) · **W004** registered beneficiary with no access (custody successors
excepted) · **W005** release date already passed · **I001** verbatim access to all entries. Warning lines are
underlined in the editor and marked in the gutter.

**Why both static and dynamic analysis?** The analyzer only sees the program text, so it can prove things like
"line 5 repeats line 3". Whether a `tagged "celebration"` denial affects a `tagged "family"` grant depends on the
DATA (which entries carry both tags), so that is shown by the impact analysis, which runs Prolog on real facts.

## 14. New: Beneficiary invitations by email

**Simple.** The owner types the beneficiary's email. MMK emails them a link; they choose their own password and
are signed in. The owner never knows their password.

**Technical.** `invite_service.create` makes a random 256-bit token (`secrets.token_urlsafe(32)`), stores only its
SHA-256, and sends it through `email_service` (Brevo HTTPS API or SMTP, configured by environment variables). The
link is single-use, expires after 7 days, and sending a new one revokes the old one. If email is not configured,
the owner gets the link to send by text or Messenger. Tests: `tests/integration/test_invites.py`.

## 15. New: Proof of life — the language grows

**Simple.** The owner can write `require check in every 30 days`. A dashboard button says "I'm okay". If they go
quiet, the trustee and administrator see it as overdue. It never opens anything by itself.

**Technical.** A language extension end to end: 4 new keywords (lexer), `checkin_stmt` (EBNF), `parse_checkin`
(parser), a 1–365 range check (interpreter), `checkin_interval(30).` (compiler), and `checkin_status/4` (Prolog).
Prolog unit tests prove an overdue check-in releases nothing.

## 16. New: Compiler pipeline view

**Simple.** On the Legacy policy page the tabs follow the compiler: *1 · Tokens* (lexer output, including INDENT
and DEDENT), *2 · Syntax tree* (the parser's AST drawn as a tree with line:column), *3 · Prolog facts* (compiler output).

**Demo.** Validate → 1 · Tokens → point at the black INDENT/DEDENT chips ("this is how indentation becomes
structure") → 2 · Syntax tree → ProtocolDecl → PermissionRule → SelectorNode.
