"""Component 5 — Prolog fact compiler and the public ``compile_policy`` API.

The compiler turns the interpreted policy into Prolog *facts*. These exact
facts are stored with the policy version and loaded by the authorization
engine next to ``prolog/rules/access.pl`` — there is no second,
Python-only representation that decides access.

Compilation is all-or-nothing: ``compile_policy`` either returns a complete
``CompiledPolicy`` or raises ``PolicySyntaxError`` (or its subclass
``PolicySemanticError``). Callers activate a policy only from a returned
value, inside one database transaction.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Iterable

from app.domain.protocols.protocol import prolog_quote
from app.policy_language.ast.nodes import Program
from app.policy_language.interpreter.interpreter import Interpreter, PolicyIR
from app.policy_language.parser.parser import parse


@dataclass(frozen=True)
class CompiledPolicy:
    source: str
    source_hash: str
    program: Program
    ir: PolicyIR
    facts: str


def compile_ir(ir: PolicyIR) -> str:
    lines = ["% Compiled from the owner's legacy policy. Do not edit by hand."]
    for proto in ir.protocols:
        lines.extend(proto.to_prolog())
    for rel in ir.releases:
        lines.append(rel.to_prolog())
    if ir.custody:
        lines.append(f"custody_transfer({prolog_quote(ir.custody.successor)}, {ir.custody.days}).")
    if ir.default_writing_mode:
        lines.append(f"default_writing_mode({ir.default_writing_mode}).")
    if ir.checkin_days:
        lines.append(f"checkin_interval({ir.checkin_days}).")
    # Provenance: which line of the owner's policy each rule came from (used by explain/6).
    for fact, line in ir.provenance:
        lines.append(f"policy_line({fact}, {line}).")
    return "\n".join(lines) + "\n"


def compile_policy(source: str, registered_beneficiaries: Iterable[str]) -> CompiledPolicy:
    program = parse(source)
    ir = Interpreter(registered_beneficiaries).interpret(program)
    facts = compile_ir(ir)
    return CompiledPolicy(
        source=source,
        source_hash=hashlib.sha256(source.encode("utf-8")).hexdigest(),
        program=program,
        ir=ir,
        facts=facts,
    )


SAMPLE_POLICY = """protocol maria:
  may see existence of entries mentioning maria
  may read summary of entries tagged "family"

release letter "To my daughter" to maria
when date >= 2040-05-01

transfer custody to adam_jr
if trustee unavailable for 90 days

default writing mode: light_fix
"""


def provenance_facts(source: str, registered_beneficiaries: Iterable[str]) -> str:
    """policy_line/2 facts for a policy compiled before provenance existed."""
    try:
        cp = compile_policy(source, registered_beneficiaries)
    except Exception:  # an old stored policy that no longer compiles: explain without line numbers
        return ""
    return "".join(ln + "\n" for ln in cp.facts.splitlines() if ln.startswith("policy_line("))
