# Requirements Traceability Matrix

Status legend: **Verified** = implemented and covered by an automated test that was executed and passed
(see `docs/TEST_RESULTS.md`). **Implemented** = present but without a dedicated automated test.
**Partial** = only part of the requirement is met. Paths are relative to the repository root.

## Component 1 — Diary model (OOP)

| Requirement | Implementation | Test | Docs | Status |
|---|---|---|---|---|
| Owner class | `backend/app/domain/models/people.py::Owner` | `test_diary_model_oop.py::test_owner_death_freezes_policy` | DESIGN_REPORT §2 | Verified |
| Entry abstract base | `backend/app/domain/entries/entry.py::Entry` | `::test_entry_is_abstract` | DESIGN_REPORT §2 | Verified |
| ≥2 subclasses (TextEntry, LetterEntry) | same file | `::test_inheritance` | DESIGN_REPORT §2 | Verified |
| Beneficiary | `people.py::Beneficiary` | `::test_beneficiary_and_resolution` | | Verified |
| Vault | `backend/app/domain/vault/vault.py` | `::test_vault_append_only_and_chain` | | Verified |
| Protocol, Grant | `backend/app/domain/protocols/protocol.py` | `::test_protocol_and_grants_to_prolog` | | Verified |
| Encapsulation | private slots, read-only properties, `__setattr__` guard | `::test_encapsulation_blocks_mutation`, `::test_repr_does_not_leak_content` | | Verified |
| Inheritance / polymorphism / abstraction | `render`, `summary`, `describe`, `prolog_type`, `Selector.to_prolog` | `::test_polymorphic_render_and_type` | | Verified |
| Required entry fields (id, owner, type, title, content, date, tags, names, topics, prev hash, hash) | `Entry` properties; `diary_entries` table | `test_ai_and_api.py::test_create_entry_modes_and_history` | SYSTEM_ARCHITECTURE §5 | Verified |
| No unrestricted serialization | `entry_out` (owner only), `render(level)` for beneficiaries | `test_security.py::test_portal_never_lists_restricted_metadata` | | Verified |

## Component 2 — Entry processing (functional)

| Requirement | Implementation | Test | Status |
|---|---|---|---|
| Normalize | `backend/app/functional/pipeline.py::normalize` | `test_functional_pipeline.py::test_normalize` | Verified |
| Extract names and topics (no invention) | `extract_names`, `extract_topics`, `extract` | `::test_extract_names_and_topics`, `::test_extract_does_not_invent` | Verified |
| Correct | `correct` = `compose(LIGHT_FIX_RULES)` | `::test_correct` | Verified |
| Diff (additions, removals, changes) | `diff`, `diff_summary`, `apply_diff` | `::test_diff_lossless_and_meaningful` | Verified |
| Pure functions, immutable data, original untouched | frozen dataclasses, `MappingProxyType` | `::test_immutability`, `::test_identity_corrector_keeps_text` | Verified |
| Deterministic | — | `::test_deterministic` | Verified |
| Append-only storage; corrections as new versions | no update route; `Vault.append`; ORM guard; SQLite triggers | `test_security.py::test_database_rejects_updates_and_deletes`, `test_ai_and_api.py::test_create_entry_modes_and_history` | Verified |
| SHA-256 hash chain, canonical serialization | `backend/app/functional/hashing.py` | `::test_initial_and_subsequent_hash` | Verified |
| Chain verification, tamper & broken-link detection, reports | `verify_chain`, `ChainReport` | `::test_valid_chain`, `::test_modified_record_detected`, `::test_broken_chain_detected`, `::test_head_mismatch_detected` | Verified |
| `TamperDetected` raised | `assert_chain_valid`; append refused on tampered chain | `::test_modified_record_detected`, `test_security.py::test_tampered_records_detected_and_withheld` | Verified |
| Limitations documented | DESIGN_REPORT §3, Vault page | — | Implemented |

## Component 3 — Writing modes (OOP)

| Requirement | Implementation | Test | Status |
|---|---|---|---|
| Abstract interface | `backend/app/writing_modes/modes.py::WritingMode` | `test_writing_modes.py::test_abstract_base` | Verified |
| Verbatim preserves exactly | `Verbatim` | `::test_verbatim_preserves_exactly` | Verified |
| Light Fix (spelling, grammar, punctuation, voice kept) | `LightFix` | `::test_light_fix` | Verified |
| Review (reviewed version + explanations, distinct) | `Review.transform/suggest` | `::test_review_has_suggestions_and_distinct_version` | Verified |
| Polymorphic selection | `get_writing_mode` | `::test_polymorphic_selection` | Verified |
| Original never destroyed | `WritingResult.original`; stored separately | `::test_original_unchanged_after_all_modes` | Verified |
| Owner chooses mode; policy default | `EntryIn.writing_mode`; `policy_service.activate` sets default | `test_ai_and_api.py::test_policy_validate_errors_and_atomic_activation` | Verified |

## Component 4 — Access rules (SWI-Prolog)

| Requirement | Implementation | Test | Status |
|---|---|---|---|
| Actual Prolog facts and rules | `backend/prolog/rules/access.pl` | `prolog/tests/access_tests.pl` (27), `test_prolog_engine.py` | Verified |
| Deny by default | `permitted/4` | plunit `deny_by_default_no_protocol`; `test_missing_protocol_denied_by_default` | Verified |
| Deny beats allow | `\+ denied/3` in `permitted/4` | plunit `deny_beats_allow_summary`; `test_deny_overrides_allow`; `test_deny_rule_end_to_end` | Verified |
| Registered beneficiaries | `registered/1` | plunit `unregistered_person`; `test_revoked_beneficiary_loses_access` | Verified |
| Protocol-based permissions | `grants/4` | `test_permission_levels` | Verified |
| Existence / summary / verbatim | `level_rank/2`, `covers/2` | plunit level tests; `test_permission_levels` | Verified |
| Date-based release | `release/3`, `sealed/2`, `date_on_or_after/2` | plunit release tests; `test_release_dates` | Verified |
| Death-trigger freeze | `may_modify_policy/1`; owner status; DB trigger | plunit `frozen_after_death`; `test_policy_freeze`; `test_policy_modification_after_death_trigger` | Verified |
| Trustee availability & custody transfer (90 days) | `custodian/2`, `days_between/3`, `may_manage_custody/2` | plunit `custody_*`; `test_trustee_unavailability_and_custody`; `test_custody_transfer_flow` | Verified |
| Custody grants no content | no `grants/4` clause for custody | plunit `custody_grants_no_content`; `test_custody_transfer_flow` | Verified |
| Authorization before retrieval | `assistant.ask`, `ToolBox._rows`, portal routes | scenario tests with `SpyProvider`; `test_restricted_entries_never_reach_model` | Verified |
| Typed exceptions for denial | `AccessDenied`, `AuthorizationUnavailable`, `PolicyFrozen` | `test_security.py` | Verified |
| No Python if/else authorization | Python only builds facts and parses answers | code review; `test_missing_prolog_*` (nothing works without Prolog) | Verified |

## Component 5 — Legacy policy language

| Requirement | Implementation | Test | Status |
|---|---|---|---|
| EBNF grammar | `docs/LEGACY_POLICY_EBNF.md` §2; mirrored in `parser.py` docstring | `test_recursive_descent_methods_exist_per_nonterminal` | Verified |
| Lexer (keywords, identifiers, strings, dates, integers, operators, punctuation, indentation; errors) | `backend/app/policy_language/lexer/lexer.py` | `test_lexer_valid_tokens`, `test_lexer_integers_colon_indent`, `test_lexer_invalid` (6) | Verified |
| Recursive-descent parser with line/column | `parser/parser.py` | `test_parse_sample_policy`, `test_parse_variants`, `test_parser_errors_have_locations` (12) | Verified |
| AST | `ast/nodes.py` | `test_parse_sample_policy` | Verified |
| Interpreter + semantic validation | `interpreter/interpreter.py` | `test_semantic_errors` (6), `test_conflict_warning` | Verified |
| Prolog fact compiler (facts actually used) | `compiler/compiler.py`; `policy_versions.compiled_facts` consumed by `authorization_service` | `test_compile_sample_to_prolog_facts`, `test_deny_rule_end_to_end` | Verified |
| Four statement types | protocol, release, custody, default mode | `test_parse_sample_policy` | Verified |
| Never silently discard malformed lines | parser raises on every unexpected token | `test_parser_never_silently_drops_lines` | Verified |
| `PolicySyntaxError`; atomic activation | `exceptions`, `policy_service.activate` | `test_policy_validate_errors_and_atomic_activation` | Verified |
| ≥3 sample programs, valid/invalid examples | `docs/LEGACY_POLICY_EBNF.md` §6–7 (compile-checked) | `docs/PARSER_TESTS.md` (generated) | Verified |

## Component 6 — Grounded AI

| Requirement | Implementation | Test | Status |
|---|---|---|---|
| Configurable model, backend only, env vars | `ai/providers/*`, `core/config.py` | `test_health_and_openapi` (provider reported) | Implemented |
| Mock provider, not misrepresented | `MockProvider` (`is_real_model=False`), UI banners | `test_health_and_openapi` | Verified |
| Real provider | `OpenAICompatibleProvider` | — (no live model in tests) | **Implemented, not tested against a live model** |
| Tools: search, check access (Prolog), content, summaries, citations | `ai/tools/toolbox.py` | `test_authorized_vs_unauthorized_search`, `test_tools_reject_unknown_tools_ids_and_extra_args` | Verified |
| Model has no DB/vault/Prolog-admin/policy access | ToolBox design | `test_toolbox_has_no_admin_or_policy_tools` | Verified |
| System prompt rules | `ai/prompts/system_prompt.py` | `test_system_prompt_rules` | Verified |
| Citations by date, validated, no fabrication | `assistant.validate_citations`, `_finalize` | `test_fabricated_citation_is_not_presented_as_grounded`, `test_uncited_answer_with_content_is_unverified`, scenario 2 & 4 | Verified |
| Permission-aware responses | `_finalize`, `MockProvider` | scenarios 1–6 | Verified |
| Unauthorized entries never reach the model | authorization-first, ToolBox | `test_restricted_entries_never_reach_model`, scenario spies | Verified |
| Fail closed | `AuthorizationUnavailable` | `test_missing_prolog_runtime_fails_closed` | Verified |
| Provider failure safe | `AIProviderError` → 502 | `test_provider_failure_is_safe` | Verified |

## Scenarios, exceptions, data, security

| Requirement | Test | Status |
|---|---|---|
| Scenario 1 – existence | `test_instructor_scenarios.py::test_scenario_1_existence_access`; `e2e/scenarios.spec.ts` | Verified |
| Scenario 2 – family summary | `::test_scenario_2_family_summary`; e2e | Verified |
| Scenario 3 – unreleased letter | `::test_scenario_3_unreleased_letter`; e2e | Verified |
| Scenario 4 – released letter | `::test_scenario_4_released_letter`; e2e | Verified |
| Scenario 5 – restricted business | `::test_scenario_5_restricted_business`; e2e | Verified |
| Scenario 6 – no protocol | `::test_scenario_6_no_protocol`, `::test_scenario_5_and_6_responses_identical`; e2e | Verified |
| `AccessDenied`, `AmbiguousName`, `TamperDetected`, `PolicySyntaxError` | unit + security tests (`test_ambiguous_name_not_guessed`, `test_beneficiary_and_resolution`) | Verified |
| Safe errors, no stack traces | `main.py` handlers; `test_error_responses_hide_internals` | Verified |
| Normalized schema, migrations | `database/models.py`, `migrations/versions/0001_initial_schema.py`; `alembic check` clean | Verified (template DB in tests is built by the migration) |
| Password hashing, JWT, roles, CORS, rate limiting, safe logging | `security/auth.py`, `main.py`, `services/common.audit` | `test_invalid_authentication`, `test_login_rate_limited`, `test_beneficiary_cannot_use_owner_endpoints`, `test_audit_log_never_contains_content` | Verified |
| Direct record retrieval blocked | `api/portal.py::portal_entry` | `test_direct_record_retrieval_attempts` | Verified |
| Death trigger is controlled admin simulation | `api/admin.py`, confirmation phrase | `test_policy_modification_after_death_trigger` | Verified |
| Fictional data only | `app/seed.py` | — | Implemented |

## Frontend & documentation

| Requirement | Implementation | Test | Status |
|---|---|---|---|
| Landing, auth, owner dashboard, diary, writing modes, beneficiaries, policy editor, portal, assistant, vault, settings, legal disclaimer | `frontend/src/pages/**` | Vitest (`src/test/components.test.tsx`), Playwright scenarios, manual screenshots at 1366×860 and 390×844 (no horizontal overflow) | Verified (scenario flows) / Implemented (other screens, manually checked) |
| Responsive / mobile | Tailwind layouts, mobile drawer, mobile list views | Playwright `mobile` project (Pixel 7) | Verified for scenario flows |
| Required documents | `docs/*.md`, `README.md` | — | Implemented |
