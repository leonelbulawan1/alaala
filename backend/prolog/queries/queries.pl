:- encoding(utf8).
/*  Alaala — query entry points called from Python.
    Each q_* predicate prints a machine-readable answer on stdout.
    Any error prints "ERROR\t<message>" so the caller fails closed. */

run(Goal) :-
    catch(( call(Goal) -> true ; writeln('FAIL') ),
          E,
          ( message_to_codes(E, Msg), format("ERROR\t~s~n", [Msg]) )),
    halt(0).

message_to_codes(E, Codes) :- format(codes(Codes), "~q", [E]).

q_access_map(B, Today) :-
    writeln('BEGIN'),
    forall(max_level(B, E, Today, L), format("~w\t~w~n", [E, L])),
    writeln('END').

q_permitted(B, E, L, Today) :-
    ( permitted(B, E, L, Today) -> writeln(allow) ; writeln(deny) ).

q_custodian(Today) :-
    custodian(C, Today), format("~w~n", [C]).

q_may_modify_policy(Actor) :-
    ( may_modify_policy(Actor) -> writeln(yes) ; writeln(no) ).

q_may_manage_custody(Person, Op, Today) :-
    ( may_manage_custody(Person, op(Op, Today)) -> writeln(yes) ; writeln(no) ).

q_check :- writeln('alaala-prolog-ok').
