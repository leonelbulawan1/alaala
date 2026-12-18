:- encoding(utf8).
/*  Alaala — Component 4: Access rules (logic programming, SWI-Prolog)

    This file contains ONLY rules. Facts come from two places and are
    loaded alongside it at query time:

      1. Policy facts compiled from the owner's legacy policy program
         (protocol/1, allow/3, deny/3, release/3, custody_transfer/2,
         default_writing_mode/1).
      2. Runtime facts generated from the database
         (owner/1, owner_status/1, policy_frozen/0, beneficiary/1,
          entry/3, entry_title/2, entry_tag/2, entry_mentions/2,
          entry_topic/2, integrity_ok/1, trustee/1,
          trustee_unavailable_since/2).

    Dates are date(Year, Month, Day) terms.

    Principles
      * Deny by default: permitted/4 succeeds only when a grant is PROVEN.
        There is no rule that permits in the absence of an allow/release.
      * Deny beats allow: permitted/4 requires \+ denied/3, so the order
        of clauses or facts cannot let an allow win over a deny.
      * Letters are governed exclusively by release/3 statements. Generic
        protocol selectors never match letters.
      * Tampered entries (no integrity_ok/1 fact) are never released.
*/



:- dynamic
       owner/1, owner_status/1, policy_frozen/0,
       beneficiary/1, protocol/1, allow/3, deny/3, release/3,
       custody_transfer/2, default_writing_mode/1,
       entry/3, entry_title/2, entry_tag/2, entry_mentions/2, entry_topic/2,
       integrity_ok/1, trustee/1, trustee_unavailable_since/2,
       policy_line/2, checkin_interval/1, last_checkin/1.

:- discontiguous grants/4, custodian/2.

/* ------------------------------------------------------------------
   Permission levels: existence < summary < verbatim
   ------------------------------------------------------------------ */

level_rank(existence, 1).
level_rank(summary,   2).
level_rank(verbatim,  3).

%% covers(+Granted, +Requested): a higher grant implies the lower levels.
covers(Granted, Requested) :-
    level_rank(Granted, G),
    level_rank(Requested, R),
    R =< G.

/* ------------------------------------------------------------------
   Dates
   ------------------------------------------------------------------ */

date_on_or_after(date(Y1,M1,D1), date(Y2,M2,D2)) :-
    ( Y1 > Y2
    ; Y1 =:= Y2, M1 > M2
    ; Y1 =:= Y2, M1 =:= M2, D1 >= D2
    ), !.

days_between(date(Y1,M1,D1), date(Y2,M2,D2), Days) :-
    date_time_stamp(date(Y1,M1,D1,0,0,0,0,-,-), S1),
    date_time_stamp(date(Y2,M2,D2,0,0,0,0,-,-), S2),
    Days is round((S2 - S1) / 86400).

/* ------------------------------------------------------------------
   Who is a registered beneficiary with a protocol
   ------------------------------------------------------------------ */

registered(B) :- beneficiary(B).

has_protocol(B) :- protocol(B).
has_protocol(B) :- release(_, B, _).

/* ------------------------------------------------------------------
   Selectors: which entries a rule talks about.
   Generic selectors apply to non-letter entries only.
   ------------------------------------------------------------------ */

matches(E, all)            :- entry(E, Type, _), Type \== letter.
matches(E, mentioning(N))  :- entry(E, Type, _), Type \== letter, entry_mentions(E, N).
matches(E, tagged(T))      :- entry(E, Type, _), Type \== letter, entry_tag(E, T).
matches(E, about(T))       :- entry(E, Type, _), Type \== letter, entry_topic(E, T).
matches(E, letter(Title))  :- entry(E, letter, _), entry_title(E, Title).

/* ------------------------------------------------------------------
   Grants (allow side)
   ------------------------------------------------------------------ */

%% Protocol grant: allow(B, GrantedLevel, Selector).
grants(B, E, Level, _Today) :-
    protocol(B),
    allow(B, Granted, Selector),
    matches(E, Selector),
    covers(Granted, Level).

%% Release grant: on/after the release date the named beneficiary may read
%% the letter verbatim (which implies summary and existence).
grants(B, E, Level, Today) :-
    release(Title, B, ReleaseDate),
    matches(E, letter(Title)),
    date_on_or_after(Today, ReleaseDate),
    covers(verbatim, Level).

/* ------------------------------------------------------------------
   Denials and sealing (deny side)
   ------------------------------------------------------------------ */

%% A denial at level D blocks D and every higher level.
denied(B, E, Level) :-
    deny(B, DeniedLevel, Selector),
    matches(E, Selector),
    level_rank(DeniedLevel, D),
    level_rank(Level, R),
    R >= D.

%% A letter with a future release date is sealed for everyone.
sealed(E, Today) :-
    entry(E, letter, _),
    entry_title(E, Title),
    release(Title, _, ReleaseDate),
    \+ date_on_or_after(Today, ReleaseDate).

/* ------------------------------------------------------------------
   The decision
   ------------------------------------------------------------------ */

%% permitted(+Beneficiary, ?Entry, +Level, +Today)
permitted(B, E, Level, Today) :-
    level_rank(Level, _),
    registered(B),
    has_protocol(B),
    entry(E, _, _),
    integrity_ok(E),
    once(grants(B, E, Level, Today)),
    \+ denied(B, E, Level),
    \+ sealed(E, Today).

%% max_level(+B, ?E, +Today, -Level): the highest permitted level per entry.
max_level(B, E, Today, Level) :-
    entry(E, _, _),
    best_level(B, E, Today, Level).

best_level(B, E, Today, Level) :-
    member(Level, [verbatim, summary, existence]),
    permitted(B, E, Level, Today),
    !.

/* ------------------------------------------------------------------
   Death trigger: policy freeze
   ------------------------------------------------------------------ */

%% Only the living owner may modify the policy, and never once frozen.
may_modify_policy(Actor) :-
    owner(Actor),
    \+ owner_status(deceased),
    \+ policy_frozen.

/* ------------------------------------------------------------------
   Custody transfer
   "transfer custody to adam_jr if trustee unavailable for 90 days"
   The trustee's unavailability is recorded as a start date; custody
   transfers once Today - Since >= Days and the successor is registered.
   ------------------------------------------------------------------ */

custodian(Successor, Today) :-
    custody_transfer(Successor, Days),
    registered(Successor),
    trustee(T),
    trustee_unavailable_since(T, Since),
    days_between(Since, Today, Elapsed),
    Elapsed >= Days,
    !.
custodian(T, _Today) :-
    trustee(T),
    !.
custodian(none, _Today).

%% Custody gives custody-management operations only — never diary content.
custody_operation(verify_integrity).
custody_operation(view_vault_status).
custody_operation(view_policy_status).

may_manage_custody(Person, op(Op, Today)) :-
    owner_status(deceased),
    custody_operation(Op),
    custodian(Current, Today),      % compute with an unbound variable, then compare
    Current \== none,
    Person == Current.

/* ------------------------------------------------------------------
   Proof of life: "require check in every 30 days"
   A missed check-in only RAISES AN ALERT. It never releases content and
   never triggers the death workflow: that still needs the administrator.
   ------------------------------------------------------------------ */

%% checkin_status(+Today, -Status, -DaysSince, -Interval)
checkin_status(Today, Status, Since, N) :-
    checkin_interval(N),
    last_checkin(Last),
    days_between(Last, Today, Since),
    (   Since > N       -> Status = overdue
    ;   Since >= N - 3  -> Status = due_soon
    ;   Status = ok
    ),
    !.
checkin_status(_Today, not_required, 0, 0) :-
    \+ checkin_interval(_), !.
checkin_status(_Today, never, 0, N) :-        % required, but never checked in yet
    checkin_interval(N).

/* ------------------------------------------------------------------
   Explanation (proof trace)
   explain/6 re-runs the same conditions that permitted/4 checks and
   reports each one as a step, naming the policy fact that fired and the
   line of the owner's policy it was compiled from (policy_line/2).
   The Decision is taken from permitted/4 itself, so an explanation can
   never disagree with the real decision.
   ------------------------------------------------------------------ */

line_of(Fact, Line) :- ( policy_line(Fact, Line) -> true ; Line = 0 ).

%% explain(+B, +E, +Level, +Today, -Steps, -Decision)
explain(B, E, Level, Today, Steps, Decision) :-
    findall(S, explain_step(B, E, Level, Today, S), Steps),
    ( permitted(B, E, Level, Today) -> Decision = allow ; Decision = deny ).

check(Goal, ok)   :- call(Goal), !.
check(_,    fail).

explain_step(B, _, _, _, step(registered, R, none, 0))   :- check(registered(B), R).
explain_step(B, _, _, _, step(has_protocol, R, none, 0)) :- check(has_protocol(B), R).
explain_step(_, E, _, _, step(integrity, R, none, 0))    :- check(integrity_ok(E), R).
explain_step(B, E, Level, Today, S)                      :- grant_step(B, E, Level, Today, S).
explain_step(B, E, Level, _, step(denied, fail, deny(B, D, Sel), Line)) :-
    deny(B, D, Sel), matches(E, Sel),
    level_rank(D, DR), level_rank(Level, R), R >= DR,
    line_of(deny(B, D, Sel), Line).
explain_step(_, E, _, Today, step(sealed, fail, release(T, W, Dt), Line)) :-
    entry(E, letter, _), entry_title(E, T), release(T, W, Dt),
    \+ date_on_or_after(Today, Dt),
    line_of(release(T, W, Dt), Line).

%% Which allow side applies (or almost applies) to this entry.
grant_step(B, E, Level, _, step(grant, ok, allow(B, G, Sel), Line)) :-
    protocol(B), allow(B, G, Sel), matches(E, Sel), covers(G, Level),
    line_of(allow(B, G, Sel), Line).
grant_step(B, E, Level, _, step(grant_too_low, fail, allow(B, G, Sel), Line)) :-
    protocol(B), allow(B, G, Sel), matches(E, Sel), \+ covers(G, Level),
    line_of(allow(B, G, Sel), Line).
grant_step(B, E, Level, Today, step(release, ok, release(T, B, Dt), Line)) :-
    release(T, B, Dt), matches(E, letter(T)),
    date_on_or_after(Today, Dt), covers(verbatim, Level),
    line_of(release(T, B, Dt), Line).
grant_step(B, E, _, Today, step(release_pending, fail, release(T, B, Dt), Line)) :-
    release(T, B, Dt), matches(E, letter(T)),
    \+ date_on_or_after(Today, Dt),
    line_of(release(T, B, Dt), Line).
grant_step(B, E, Level, Today, step(no_grant, fail, none, 0)) :-
    \+ grants(B, E, Level, Today).
