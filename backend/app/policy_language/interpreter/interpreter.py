"""Component 5 — Interpreter: walks the AST, validates meaning, and builds
the internal policy representation (domain Protocol / Grant objects).

Semantic checks (all raise PolicySemanticError with line/column):
  * protocol, release and custody targets must be registered beneficiaries
  * a beneficiary may have only one protocol block
  * release dates must be real calendar dates
  * a letter title may only be released once per beneficiary
  * custody days must be between 1 and 3650
  * at most one custody statement and one default writing mode
  * writing mode must be verbatim, light_fix or review
  * a rule that is both allowed and denied at the same level is reported
    as a warning (deny will win; this is legal but probably unintended)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Iterable

from app.domain.protocols.protocol import (AboutSelector, AllEntriesSelector, Grant, MentioningSelector,
                                           Protocol, ReleaseGrant, Selector, TaggedSelector)
from app.exceptions import PolicySemanticError
from app.policy_language.ast.nodes import (CheckInStmt, CustodyStmt, DefaultModeStmt, Program, ProtocolDecl,
                                           ReleaseStmt, SelectorNode)

WRITING_MODES = ("verbatim", "light_fix", "review")


@dataclass(frozen=True)
class CustodyRule:
    successor: str
    days: int


@dataclass(frozen=True)
class PolicyIR:
    protocols: tuple[Protocol, ...] = ()
    releases: tuple[ReleaseGrant, ...] = ()
    custody: CustodyRule | None = None
    default_writing_mode: str | None = None
    warnings: tuple[str, ...] = field(default_factory=tuple)
    #: (prolog fact without the final '.', source line) — used to explain decisions.
    provenance: tuple[tuple[str, int], ...] = field(default_factory=tuple)
    #: proof-of-life interval in days (``require check in every N days``)
    checkin_days: int | None = None

    def summary(self) -> list[dict]:
        out: list[dict] = []
        for p in self.protocols:
            out.append({"type": "protocol", "beneficiary": p.beneficiary, "rules": p.describe()})
        for r in self.releases:
            out.append({"type": "release", "title": r.title, "beneficiary": r.beneficiary,
                        "release_date": r.release_date.isoformat(),
                        "meaning": f"From {r.release_date.isoformat()}, {r.beneficiary} may read "
                                   f"the letter “{r.title}” in full. Before then it is sealed."})
        if self.custody:
            out.append({"type": "custody", "successor": self.custody.successor, "days": self.custody.days,
                        "meaning": f"If the trustee is unavailable for {self.custody.days} days, custody "
                                   f"passes to {self.custody.successor} (custody grants no diary content)."})
        if self.default_writing_mode:
            out.append({"type": "default_writing_mode", "mode": self.default_writing_mode})
        if self.checkin_days:
            out.append({"type": "checkin", "days": self.checkin_days,
                        "meaning": f"The owner confirms they are well at least every {self.checkin_days} days. "
                                   f"A missed check-in alerts the trustee and the administrator; it never "
                                   f"releases anything by itself."})
        return out


def _selector(node: SelectorNode) -> Selector:
    if node.kind == "mentioning":
        return MentioningSelector(node.value or "")
    if node.kind == "tagged":
        return TaggedSelector(node.value or "")
    if node.kind == "about":
        return AboutSelector(node.value or "")
    return AllEntriesSelector()


class Interpreter:
    def __init__(self, registered_beneficiaries: Iterable[str]):
        self.registered = frozenset(b.lower() for b in registered_beneficiaries)

    def _check_beneficiary(self, name: str, line: int, column: int, role: str) -> str:
        handle = name.lower()
        if handle not in self.registered:
            raise PolicySemanticError(
                f"'{name}' is not a registered beneficiary ({role}). Register them before "
                f"referring to them in the policy", line, column)
        return handle

    def interpret(self, program: Program) -> PolicyIR:
        protocols: dict[str, Protocol] = {}
        releases: list[ReleaseGrant] = []
        custody: CustodyRule | None = None
        mode: str | None = None
        checkin: int | None = None
        warnings: list[str] = []
        provenance: list[tuple[str, int]] = []

        for stmt in program.statements:
            if isinstance(stmt, ProtocolDecl):
                who = self._check_beneficiary(stmt.beneficiary, stmt.line, stmt.column, "protocol")
                if who in protocols:
                    raise PolicySemanticError(f"Duplicate protocol for '{who}'", stmt.line, stmt.column)
                proto = Protocol(who)
                seen: dict[tuple[str, str], str] = {}
                for rule in stmt.rules:
                    if rule.selector.kind == "mentioning":
                        if not rule.selector.value:
                            raise PolicySemanticError("Missing name", rule.line, rule.column)
                    sel = _selector(rule.selector)
                    key = (rule.level, sel.to_prolog())
                    if key in seen and seen[key] != rule.effect:
                        warnings.append(f"Line {rule.line}: {who} is both allowed and denied "
                                        f"{rule.level} of {sel.describe()}; the denial wins.")
                    seen[key] = rule.effect
                    g = Grant(who, rule.level, sel, rule.effect)
                    proto.add(g)
                    provenance.append((g.to_prolog().rstrip("."), rule.line))
                protocols[who] = proto
            elif isinstance(stmt, ReleaseStmt):
                who = self._check_beneficiary(stmt.beneficiary, stmt.line, stmt.column, "letter release")
                try:
                    when = date.fromisoformat(stmt.release_date)
                except ValueError:
                    raise PolicySemanticError(f"'{stmt.release_date}' is not a real calendar date",
                                              stmt.line, stmt.column) from None
                if any(r.title == stmt.title and r.beneficiary == who for r in releases):
                    raise PolicySemanticError(f"The letter “{stmt.title}” is already released to {who}",
                                              stmt.line, stmt.column)
                rel = ReleaseGrant(stmt.title, who, when)
                releases.append(rel)
                provenance.append((rel.to_prolog().rstrip("."), stmt.line))
            elif isinstance(stmt, CustodyStmt):
                if custody is not None:
                    raise PolicySemanticError("Only one custody transfer statement is allowed",
                                              stmt.line, stmt.column)
                who = self._check_beneficiary(stmt.successor, stmt.line, stmt.column, "custody successor")
                if not 1 <= stmt.days <= 3650:
                    raise PolicySemanticError("Custody days must be between 1 and 3650", stmt.line, stmt.column)
                custody = CustodyRule(who, stmt.days)
            elif isinstance(stmt, DefaultModeStmt):
                if mode is not None:
                    raise PolicySemanticError("Default writing mode is declared twice", stmt.line, stmt.column)
                if stmt.mode not in WRITING_MODES:
                    raise PolicySemanticError(
                        f"Unknown writing mode '{stmt.mode}'; use verbatim, light_fix or review",
                        stmt.line, stmt.column)
                mode = stmt.mode
            elif isinstance(stmt, CheckInStmt):
                if checkin is not None:
                    raise PolicySemanticError("Only one check-in statement is allowed", stmt.line, stmt.column)
                if not 1 <= stmt.days <= 365:
                    raise PolicySemanticError("Check-in interval must be between 1 and 365 days",
                                              stmt.line, stmt.column)
                checkin = stmt.days
            else:  # pragma: no cover - parser cannot produce other nodes
                raise PolicySemanticError("Unsupported statement", stmt.line, stmt.column)

        return PolicyIR(tuple(protocols.values()), tuple(releases), custody, mode, tuple(warnings),
                        tuple(provenance), checkin)
