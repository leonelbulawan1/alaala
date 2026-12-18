# Project Features

## Mandatory features (summary)

The six required components and the six instructor scenarios — see `README.md` and
`docs/REQUIREMENTS_TRACEABILITY.md`.

## Extra features

These support the mandatory requirements; none replaces one, and none bypasses the access protocol.
Per the handout, extra features must be **disclosed to the instructor** — the team should do so before the
defense (status below).

| Feature | Paradigm | Why this paradigm | Respects the access protocol because… | Tests | Disclosed to instructor |
|---|---|---|---|---|---|
| **Owner access preview** (Beneficiaries → *Preview access*) | Logic programming (Prolog `max_level/4`) + scripting | Shows the real Prolog decision instead of re-implementing it | Owner-only endpoint over the owner's own data; Prolog decides | `test_unauthorized_metadata_via_owner_preview_is_owner_only`, `test_deny_rule_end_to_end` | ☐ |
| **Explicit denials in the policy language** (`may not …`) | Language design + logic programming | Needed to demonstrate “deny beats allow” with real policies | Compiles to `deny/3`, enforced by `permitted/4` | `test_deny_compiles`, `test_deny_rule_end_to_end`, plunit deny tests | ☐ |
| **`about "topic"` and `all entries` selectors; `read full text of` synonym** | Language design | Small, natural extensions of the selector grammar | Compile to `about/1`, `all`; letters still excluded | `test_parse_variants` | ☐ |
| **Simulation console** (simulated date, trustee unavailability, death trigger, tamper demo) | Scripting (admin API) | Demonstrates time- and event-based rules during a live defense | Admin-only, disabled by `ALAALA_ALLOW_SIMULATION=false`; custody and freeze decided by Prolog | `test_policy_modification_after_death_trigger`, `test_custody_transfer_flow`, `test_tampered_records_detected_and_withheld` | ☐ |
| **Custodian panel** for the custody successor | Logic programming (`may_manage_custody/2`) | Custody operations are a policy decision | Shows integrity/policy status only, never content | `test_custody_transfer_flow` | ☐ |
| **Security event log** | OOP (service) + functional (immutable report dicts) | Audit trail for the vault | Refuses content-bearing keys | `test_audit_log_never_contains_content` | ☐ |
| **Writing-mode playground** (Writing modes page) | OOP (polymorphic modes) | Lets the owner see each mode before choosing | Uses the owner's own text; nothing stored | `test_writing_mode_preview` | ☐ |
| **Policy version viewer** | Language design | Shows preserved history required by the freeze rules | Owner only | `test_policy_validate_errors_and_atomic_activation` | ☐ |
| **Environment check & evidence generators** (`scripts/`) | Scripting | Reproducible setup and test evidence | Read-only tooling | run manually | n/a (tooling) |

## Optional features from the handout — not implemented

Voice entries, photo/document entries, splitting the vault key among trustees, memory timeline, mood summaries,
group-based permissions, dead-man's-switch check-in. They were intentionally not started because the handout says
optional features come only after the mandatory components and must be disclosed first. Ideas for them are in
`docs/DESIGN_REPORT.md` §10.
