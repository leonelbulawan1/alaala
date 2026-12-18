# Prolog Access Rules (Component 4)

Rules: `backend/prolog/rules/access.pl` · Query entry points: `backend/prolog/queries/queries.pl`
Native tests: `backend/prolog/tests/access_tests.pl` (27 plunit tests) · Python bridge: `backend/app/authorization/`

The rule file contains **only rules**. At query time it is consulted together with two sets of facts:
the owner's **compiled policy** (`policy_versions.compiled_facts`, produced by the LPL compiler) and **runtime facts**
generated from database metadata (`app/authorization/facts.py`). No entry *content* is ever written to Prolog.

## 1. Facts (predicates supplied at query time)

| Predicate | Source | Meaning |
|---|---|---|
| `protocol(B)` | policy | B has a protocol block |
| `allow(B, Level, Selector)` | policy | B may access `Level` of entries matching `Selector` |
| `deny(B, Level, Selector)` | policy | explicit denial of `Level` and higher |
| `release(Title, B, date(Y,M,D))` | policy | letter `Title` released to B on/after the date |
| `custody_transfer(B, Days)` | policy | successor after `Days` of trustee unavailability |
| `default_writing_mode(M)` | policy | owner's default mode (informational) |
| `owner(O)` | runtime | the owner's handle |
| `owner_status(alive|deceased)` | runtime | death-trigger state |
| `policy_frozen` | runtime | the active version is frozen |
| `beneficiary(B)` | runtime | B is registered **and active** |
| `entry(E, Type, date(Y,M,D))` | runtime | current (non-superseded) entry; Type ∈ {text, letter} |
| `entry_title(E, Title)` / `entry_tag(E, T)` / `entry_mentions(E, Handle)` / `entry_topic(E, T)` | runtime | metadata |
| `integrity_ok(E)` | runtime | E and every record before it verify in the hash chain, and the chain head matches the trusted head |
| `trustee(T)` / `trustee_unavailable_since(T, date(…))` | runtime | trustee and recorded unavailability |

Selectors: `all`, `mentioning(Handle)`, `tagged(Tag)`, `about(Topic)`, `letter(Title)`.

## 2. Rules

| Predicate | Definition (summary) |
|---|---|
| `level_rank/2` | existence = 1, summary = 2, verbatim = 3 |
| `covers(G, R)` | a grant at level G covers request R when rank(R) ≤ rank(G) |
| `date_on_or_after/2` | explicit component-wise comparison of `date(Y,M,D)` terms |
| `days_between/3` | whole days between two dates via `date_time_stamp/2` |
| `registered(B)` | `beneficiary(B)` |
| `has_protocol(B)` | `protocol(B)` or B is named in some `release/3` |
| `matches(E, Sel)` | `all/mentioning/tagged/about` match **non-letter** entries; `letter(Title)` matches letters by title |
| `grants(B, E, L, Today)` | (a) protocol grant: `allow(B, G, Sel)`, `matches(E, Sel)`, `covers(G, L)`; (b) release grant: `release(Title, B, D)`, `matches(E, letter(Title))`, `date_on_or_after(Today, D)`, `covers(verbatim, L)` |
| `denied(B, E, L)` | `deny(B, D, Sel)`, `matches(E, Sel)`, rank(L) ≥ rank(D) |
| `sealed(E, Today)` | E is a letter whose release date is after Today |
| **`permitted(B, E, L, Today)`** | `level_rank(L,_)`, `registered(B)`, `has_protocol(B)`, `entry(E,_,_)`, `integrity_ok(E)`, `once(grants(B,E,L,Today))`, `\+ denied(B,E,L)`, `\+ sealed(E,Today)` |
| `max_level(B, E, Today, L)` | highest of verbatim / summary / existence that is permitted |
| `may_modify_policy(A)` | `owner(A)`, `\+ owner_status(deceased)`, `\+ policy_frozen` |
| `custodian(C, Today)` | successor if `custody_transfer(C, N)`, `registered(C)`, trustee unavailable ≥ N days; else the trustee; else `none` |
| `may_manage_custody(P, op(Op, Today))` | owner deceased, Op ∈ {verify_integrity, view_vault_status, view_policy_status}, P is the current custodian |

## 3. Design guarantees

**Deny by default.** `permitted/4` is the only rule that ever yields access, and its body requires a proven
`grants/4`. There is no default clause, no `\+ deny → allow` shortcut, and a missing fact simply makes the goal
fail. A registered beneficiary without a protocol (`jose`) and an unregistered person both get nothing.

**Deny beats allow.** The denial is a negated *condition* inside the same conjunction (`\+ denied(B,E,L)`), not a
competing clause, so clause order, fact order or how many allow rules exist cannot let an allow win.
A denial at level D blocks D and every higher level; lower levels stay available (e.g. `may not read summary of …`
still permits existence).

**Release dates.** Dates are `date(Y,M,D)` terms compared explicitly with `date_on_or_after/2` (never string
comparison). Before the release date the letter is `sealed/2` for everyone — even someone who would otherwise match
it — so no protocol rule can leak it early. The release statement *is* the grant: on/after the date the named
beneficiary has verbatim access without needing a separate verbatim rule (instructor scenario 4).

**Letters are release-only.** Generic selectors never match letters, so “entries mentioning maria” cannot reveal
the existence of a sealed letter that mentions Maria.

**Integrity.** Entries without `integrity_ok/1` (tampered, or after a broken link, or when the trusted head does
not match) are never permitted at any level.

**Death-trigger freeze.** Before the trigger the owner may modify the policy (`may_modify_policy/1` succeeds and
versions are preserved). After it, `owner_status(deceased)` and `policy_frozen` make it fail; the API returns 409,
and a SQLite trigger additionally blocks any change to a frozen `policy_versions` row. Access decisions keep using
the frozen version's facts.

**Custody transfer.** Trustee unavailability is recorded as a start date (`trustees.unavailable_since`, set through
the admin simulation console). Custody transfers when `days_between(Since, Today) ≥ Days` **and** the successor is
a registered beneficiary. Custody only enables custody operations (integrity checks, vault/policy status); it adds no
`grants/4` clause, so it never grants diary content (tested: `custody_grants_no_content`).

## 4. Integration with Python

`PrologEngine` (`app/authorization/prolog_engine.py`) runs:

```
swipl -q -f none -g "consult(['access.pl','queries.pl','<temp facts>.pl'])" -g "run(q_access_map('maria', date(2026,12,18)))" -t halt
```

* A fresh process per decision → no shared mutable knowledge base between concurrent requests.
* `run/1` catches exceptions and prints `ERROR …`; any error, warning, timeout, non-zero exit or malformed output
  raises `AuthorizationUnavailable` → HTTP 503 → **deny**.
* Chosen over PySwip because it needs no native binding matched to the SWI-Prolog build (important on Windows) and
  cannot leak facts between threads. Cost ≈ 40–80 ms per query; the access map is computed in one call.

## 5. Example queries and results

Facts: the sample policy plus `e_grad` (tagged family, mentions maria), `e_drive` (travel, mentions maria),
`e_loan` (business), `e_letter` (letter “To my daughter”), trustee `atty_reyes` unavailable since 2041-01-01.
These results were produced by running SWI-Prolog 9.0.4:

```prolog
?- permitted(maria, e_grad, summary, date(2026,12,18)).         % tagged family
true.
?- permitted(maria, e_drive, summary, date(2026,12,18)).        % only mentions maria → existence
false.
?- permitted(maria, e_loan, existence, date(2026,12,18)).       % business: deny by default
false.
?- permitted(jose, E, L, date(2026,12,18)).                     % no protocol
false.
?- findall(E-L, max_level(maria, E, date(2026,12,18), L), Xs).
Xs = [e_grad-summary, e_drive-existence].
?- findall(E-L, max_level(maria, E, date(2040,5,1), L), Xs).    % release day
Xs = [e_grad-summary, e_drive-existence, e_letter-verbatim].
?- custodian(C, date(2041,3,31)).                               % 89 days
C = atty_reyes.
?- custodian(C, date(2041,4,1)).                                % 90 days
C = adam_jr.
?- may_modify_policy(adam_santos).
true.
```

The full decision matrix generated from the demo database is in `docs/ACCESS_TEST_TABLE.md`.

## 6. Tests

| Concern | Test |
|---|---|
| registered beneficiary / missing protocol / deny-by-default | plunit `deny_by_default_no_protocol`, `unregistered_person`; pytest `test_missing_protocol_denied_by_default` |
| deny overrides allow | plunit `deny_beats_allow_summary`, `deny_leaves_lower_level`; pytest `test_deny_overrides_allow`, `test_deny_rule_end_to_end` |
| existence / summary / verbatim | plunit `existence_access`, `summary_access`, `verbatim_access`, implication tests |
| release dates | plunit `letter_sealed_before_release`, `letter_released_on_date`; pytest `test_release_dates` |
| policy freeze | plunit `frozen_after_death`; pytest `test_policy_freeze`, `test_policy_modification_after_death_trigger` |
| trustee unavailability / custody | plunit `custody_*`; pytest `test_trustee_unavailability_and_custody`, `test_custody_transfer_flow` |
| tampered entries | plunit `tampered_never_released`; pytest `test_tampered_entry_not_released`, `test_tampered_records_detected_and_withheld` |
| Prolog missing / broken | pytest `test_missing_prolog_fails_closed`, `test_broken_facts_fail_closed`, `test_missing_prolog_runtime_fails_closed` |
