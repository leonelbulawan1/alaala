"""Component 5 — Static analysis (a "linter" pass) for the Legacy Policy Language.

Runs on the AST after the interpreter accepted the program, like the warning
passes of a real compiler. It never changes the meaning of a policy; it only
reports rules that are legal but probably not what the owner intended.

Every diagnostic carries a code, a severity and the source line, so the editor
can underline the exact line.

  W001  duplicate rule              the same line appears twice in one protocol
  W002  redundant grant             a wider grant on the same entries already covers it
  W003  rule overridden by denial   a "may not" rule cancels all or part of a grant
  W004  beneficiary with no access  registered, but no protocol and no letter release
  W005  letter already released     the release date is on or before today
  I001  unrestricted grant          verbatim access to all entries (allowed, but worth a second look)

Pure functions over immutable AST nodes: same program in, same diagnostics out.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date
from typing import Iterable

from app.policy_language.ast.nodes import CustodyStmt, PermissionRule, Program, ProtocolDecl, ReleaseStmt

RANK = {"existence": 1, "summary": 2, "verbatim": 3}
LEVEL_WORDS = {"existence": "see existence of", "summary": "read summary of", "verbatim": "read verbatim of"}


@dataclass(frozen=True)
class Diagnostic:
    code: str
    severity: str  # "warning" | "info"
    line: int
    message: str

    def to_dict(self) -> dict:
        return asdict(self)

    def __str__(self) -> str:
        return f"Line {self.line}: {self.message}"


def _selector_text(rule: PermissionRule) -> str:
    s = rule.selector
    if s.kind == "all":
        return "all entries"
    if s.kind == "mentioning":
        return f"entries mentioning {s.value}"
    return f'entries {s.kind} "{s.value}"'


def _covers(wide: PermissionRule, narrow: PermissionRule) -> bool:
    """True when every entry matched by ``narrow`` is also matched by ``wide``."""
    if wide.selector.kind == "all":
        return True
    return (wide.selector.kind, (wide.selector.value or "").lower()) == \
        (narrow.selector.kind, (narrow.selector.value or "").lower())


def _protocol_diagnostics(p: ProtocolDecl) -> list[Diagnostic]:
    out: list[Diagnostic] = []
    allows = [r for r in p.rules if r.effect == "allow"]
    denies = [r for r in p.rules if r.effect == "deny"]
    who = p.beneficiary.lower()

    # W001 duplicates (identical effect, level and selector)
    first_seen: dict[tuple, int] = {}
    for r in p.rules:
        key = (r.effect, r.level, r.selector.kind, (r.selector.value or "").lower())
        if key in first_seen:
            out.append(Diagnostic("W001", "warning", r.line, f"This rule repeats line {first_seen[key]}."))
        else:
            first_seen[key] = r.line

    for a in allows:
        # W002 redundant: another grant covers the same entries at an equal or higher level
        for b in allows:
            if b is a or not _covers(b, a):
                continue
            higher = RANK[b.level] > RANK[a.level]
            wider = RANK[b.level] == RANK[a.level] and b.selector.kind == "all" and a.selector.kind != "all"
            if higher or wider:
                out.append(Diagnostic(
                    "W002", "warning", a.line,
                    f"Redundant: line {b.line} already lets {who} {LEVEL_WORDS[b.level]} {_selector_text(b)}."))
                break
        # W003 a denial on the same (or all) entries at or below this level
        for d in denies:
            if not _covers(d, a) or RANK[d.level] > RANK[a.level]:
                continue
            if d.level == "existence":
                msg = (f"Never takes effect: line {d.line} denies {who} even the existence of "
                       f"{_selector_text(d)}, and a denial always beats a grant.")
            else:
                lower = "existence" if d.level == "summary" else "summary"
                msg = (f"Limited by line {d.line}: the denial wins, so {who} keeps only {lower} "
                       f"access to {_selector_text(a)}.")
            out.append(Diagnostic("W003", "warning", a.line, msg))
            break
        # I001 very broad grant
        if a.selector.kind == "all" and a.level == "verbatim":
            out.append(Diagnostic("I001", "info", a.line,
                                  f"{who} may read the full text of every entry (letters excepted)."))
    return out


def analyze(program: Program, registered: Iterable[str], today: date | None = None) -> list[Diagnostic]:
    """All diagnostics for one program, ordered by line."""
    out: list[Diagnostic] = []
    with_access: set[str] = set()
    for stmt in program.statements:
        if isinstance(stmt, ProtocolDecl):
            out += _protocol_diagnostics(stmt)
            if any(r.effect == "allow" for r in stmt.rules):
                with_access.add(stmt.beneficiary.lower())
        elif isinstance(stmt, CustodyStmt):
            with_access.add(stmt.successor.lower())  # custody is a role, not diary access
        elif isinstance(stmt, ReleaseStmt):
            with_access.add(stmt.beneficiary.lower())
            if today is not None:
                try:
                    when = date.fromisoformat(stmt.release_date)
                except ValueError:
                    continue
                if when <= today:
                    out.append(Diagnostic(
                        "W005", "warning", stmt.line,
                        f"The release date {stmt.release_date} has already passed, so “{stmt.title}” "
                        f"is readable by {stmt.beneficiary.lower()} as soon as this policy is active."))
    first_line = program.statements[0].line if program.statements else 1
    for handle in sorted(set(h.lower() for h in registered) - with_access):
        out.append(Diagnostic(
            "W004", "info", first_line,
            f"{handle} is a registered beneficiary but this policy gives them nothing "
            f"(deny by default). Remove them or add a protocol."))
    return sorted(out, key=lambda d: (d.line, d.code))
