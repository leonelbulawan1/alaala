:- encoding(utf8).
/*  Native plunit tests for the access rules.
    Run:  swipl -q -g "consult('prolog/tests/access_tests.pl'), run_tests" -t halt
*/

:- use_module(library(plunit)).
:- prolog_load_context(directory, Dir),
   atom_concat(Dir, '/../rules/access.pl', Rules),
   consult(Rules).

:- discontiguous entry/3, entry_tag/2, entry_mentions/2, entry_title/2, entry_topic/2.

% ---------------- fixture facts (fictional) ----------------
owner(owner_adam).
beneficiary(maria).
beneficiary(adam_jr).
beneficiary(stranger).          % registered but no protocol

protocol(maria).
allow(maria, existence, mentioning(maria)).
allow(maria, summary,   tagged(family)).
allow(maria, verbatim,  tagged(recipes)).
deny(maria,  summary,   tagged(private)).   % conflicts with family allow on e_conflict
release('To my daughter', maria, date(2040,5,1)).
custody_transfer(adam_jr, 90).
trustee(atty_reyes).

entry(e_fiesta,   text,   date(2019,6,1)).  entry_tag(e_fiesta, family).  entry_mentions(e_fiesta, maria).
entry(e_mention,  text,   date(2020,2,2)).  entry_mentions(e_mention, maria).
entry(e_business, text,   date(2021,3,3)).  entry_tag(e_business, business). entry_topic(e_business, business).
entry(e_conflict, text,   date(2021,4,4)).  entry_tag(e_conflict, family). entry_tag(e_conflict, private).
entry(e_recipe,   text,   date(2018,1,1)).  entry_tag(e_recipe, recipes).
entry(e_letter,   letter, date(2022,1,1)).  entry_title(e_letter, 'To my daughter'). entry_mentions(e_letter, maria).
entry(e_tampered, text,   date(2022,2,2)).  entry_tag(e_tampered, family).

integrity_ok(e_fiesta). integrity_ok(e_mention). integrity_ok(e_business).
integrity_ok(e_conflict). integrity_ok(e_recipe). integrity_ok(e_letter).
% e_tampered intentionally has no integrity_ok/1 fact.

today(date(2026,12,18)).

:- begin_tests(access).

test(deny_by_default_no_protocol, [fail]) :-
    today(T), permitted(stranger, _, _, T).
test(unregistered_person, [fail]) :-
    today(T), permitted(nobody, _, existence, T).
test(existence_access, [nondet]) :-
    today(T), permitted(maria, e_mention, existence, T).
test(existence_does_not_imply_summary, [fail]) :-
    today(T), permitted(maria, e_mention, summary, T).
test(summary_access, [nondet]) :-
    today(T), permitted(maria, e_fiesta, summary, T).
test(summary_implies_existence, [nondet]) :-
    today(T), permitted(maria, e_fiesta, existence, T).
test(summary_does_not_imply_verbatim, [fail]) :-
    today(T), permitted(maria, e_fiesta, verbatim, T).
test(verbatim_access, [nondet]) :-
    today(T), permitted(maria, e_recipe, verbatim, T).
test(no_grant_business, [fail]) :-
    today(T), permitted(maria, e_business, _, T).
test(deny_beats_allow_summary, [fail]) :-
    today(T), permitted(maria, e_conflict, summary, T).
test(deny_leaves_lower_level, [nondet]) :-
    today(T), permitted(maria, e_conflict, existence, T).
test(tampered_never_released, [fail]) :-
    today(T), permitted(maria, e_tampered, _, T).
test(letter_sealed_before_release, [fail]) :-
    permitted(maria, e_letter, _, date(2040,4,30)).
test(letter_not_matched_by_mentions, [fail]) :-
    today(T), permitted(maria, e_letter, existence, T).
test(letter_released_on_date, [nondet]) :-
    permitted(maria, e_letter, verbatim, date(2040,5,1)).
test(letter_released_after_date, [nondet]) :-
    permitted(maria, e_letter, verbatim, date(2051,1,1)).
test(letter_only_for_named_beneficiary, [fail]) :-
    permitted(adam_jr, e_letter, _, date(2051,1,1)).
test(max_level, [set(E-L == [e_conflict-existence, e_fiesta-summary, e_mention-existence, e_recipe-verbatim])]) :-
    today(T), max_level(maria, E0, T, L0), E-L = E0-L0.

:- end_tests(access).

:- begin_tests(freeze_and_custody, [setup(user:retractall(owner_status(_))), cleanup(user:retractall(owner_status(_)))]).

test(owner_may_modify_while_alive) :-
    may_modify_policy(owner_adam).
test(beneficiary_may_not_modify, [fail]) :-
    may_modify_policy(maria).
test(frozen_after_death, [fail, setup(user:assertz(owner_status(deceased))),
                          cleanup(user:retractall(owner_status(_)))]) :-
    may_modify_policy(owner_adam).
test(trustee_is_custodian_by_default, [C == atty_reyes]) :-
    custodian(C, date(2041,1,1)).
test(custody_not_transferred_at_89_days, [C == atty_reyes,
        setup(user:assertz(trustee_unavailable_since(atty_reyes, date(2041,1,1)))),
        cleanup(user:retractall(trustee_unavailable_since(_,_)))]) :-
    custodian(C, date(2041,3,31)).   % 89 days
test(custody_transferred_at_90_days, [C == adam_jr,
        setup(user:assertz(trustee_unavailable_since(atty_reyes, date(2041,1,1)))),
        cleanup(user:retractall(trustee_unavailable_since(_,_)))]) :-
    custodian(C, date(2041,4,1)).    % 90 days
test(custody_grants_no_content, [fail,
        setup(user:assertz(trustee_unavailable_since(atty_reyes, date(2041,1,1)))),
        cleanup(user:retractall(trustee_unavailable_since(_,_)))]) :-
    permitted(adam_jr, e_business, _, date(2042,1,1)).
test(custodian_may_verify_integrity_after_death,
       [setup((user:assertz(owner_status(deceased)), user:assertz(trustee_unavailable_since(atty_reyes, date(2041,1,1))))),
        cleanup((user:retractall(owner_status(_)), user:retractall(trustee_unavailable_since(_,_))))]) :-
    may_manage_custody(adam_jr, op(verify_integrity, date(2042,1,1))).
test(no_custody_ops_while_alive, [fail]) :-
    may_manage_custody(atty_reyes, op(verify_integrity, date(2042,1,1))).

:- end_tests(freeze_and_custody).

% ---------------- explanations (proof traces) ----------------
policy_line(allow(maria, summary, tagged(family)), 3).
policy_line(deny(maria, summary, tagged(private)), 5).
policy_line(release('To my daughter', maria, date(2040,5,1)), 7).

:- begin_tests(explain).

test(explain_allow_names_the_rule_and_line) :-
    today(T), explain(maria, e_fiesta, summary, T, Steps, D),
    D == allow,
    memberchk(step(grant, ok, allow(maria, summary, tagged(family)), 3), Steps).
test(explain_deny_beats_allow) :-
    today(T), explain(maria, e_conflict, summary, T, Steps, D),
    D == deny,
    memberchk(step(grant, ok, _, 3), Steps),
    memberchk(step(denied, fail, deny(maria, summary, tagged(private)), 5), Steps).
test(explain_sealed_letter_before_release) :-
    explain(maria, e_letter, verbatim, date(2040,4,30), Steps, D),
    D == deny,
    memberchk(step(release_pending, fail, _, 7), Steps),
    memberchk(step(sealed, fail, _, 7), Steps).
test(explain_released_letter) :-
    explain(maria, e_letter, verbatim, date(2040,5,1), Steps, D),
    D == allow,
    memberchk(step(release, ok, _, 7), Steps).
test(explain_no_protocol) :-
    today(T), explain(stranger, e_fiesta, existence, T, Steps, D),
    D == deny,
    memberchk(step(has_protocol, fail, none, 0), Steps),
    memberchk(step(no_grant, fail, none, 0), Steps).
test(explain_level_too_low) :-
    today(T), explain(maria, e_mention, summary, T, Steps, D),
    D == deny,
    memberchk(step(grant_too_low, fail, allow(maria, existence, mentioning(maria)), 0), Steps).
test(explain_tampered_entry) :-
    today(T), explain(maria, e_tampered, summary, T, Steps, D),
    D == deny,
    memberchk(step(integrity, fail, none, 0), Steps).
test(explanation_always_agrees_with_permitted) :-
    today(T),
    forall(( member(B, [maria, stranger, adam_jr]), entry(E, _, _), level_rank(L, _) ),
           ( explain(B, E, L, T, _, D),
             ( permitted(B, E, L, T) -> D == allow ; D == deny ) )).

:- end_tests(explain).

% ---------------- proof of life (require check in every N days) ----------------
:- begin_tests(checkin).

test(not_required_without_interval, [setup(user:retractall(checkin_interval(_)))]) :-
    checkin_status(date(2030,1,1), S, _, _), S == not_required.
test(never_checked_in, [setup((user:retractall(checkin_interval(_)), user:retractall(last_checkin(_)),
                               user:assertz(checkin_interval(30))))]) :-
    checkin_status(date(2030,1,1), S, _, N), S == never, N == 30.
test(ok_due_soon_overdue, [setup((user:retractall(checkin_interval(_)), user:retractall(last_checkin(_)),
                                  user:assertz(checkin_interval(30)), user:assertz(last_checkin(date(2030,1,1)))))]) :-
    checkin_status(date(2030,1,10), S1, D1, _), S1 == ok, D1 == 9,
    checkin_status(date(2030,1,29), S2, _, _),  S2 == due_soon,
    checkin_status(date(2030,2,5),  S3, _, _),  S3 == overdue.
test(overdue_checkin_releases_nothing, [setup((user:retractall(checkin_interval(_)), user:retractall(last_checkin(_)),
                                               user:assertz(checkin_interval(1)), user:assertz(last_checkin(date(2020,1,1)))))]) :-
    \+ permitted(maria, e_letter, verbatim, date(2030,1,1)),
    \+ permitted(stranger, e_fiesta, existence, date(2030,1,1)).

:- end_tests(checkin).
