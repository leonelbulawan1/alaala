"""Component 5 — Abstract syntax tree for the Legacy Policy Language.

Nodes are frozen dataclasses (immutable). ``to_dict`` gives a JSON view used
by the policy editor's "Parsed statements" panel.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True, slots=True)
class Node:
    line: int
    column: int

    def to_dict(self) -> dict:
        """JSON view; nested nodes keep their node name so the tree can be drawn."""
        out: dict = {"node": type(self).__name__}
        for name in self.__dataclass_fields__:
            v = getattr(self, name)
            if isinstance(v, Node):
                v = v.to_dict()
            elif isinstance(v, tuple) and v and isinstance(v[0], Node):
                v = [x.to_dict() for x in v]
            out[name] = v
        return out


@dataclass(frozen=True, slots=True)
class SelectorNode(Node):
    kind: str          # "mentioning" | "tagged" | "about" | "all"
    value: str | None  # identifier / string, or None for "all"


@dataclass(frozen=True, slots=True)
class PermissionRule(Node):
    effect: str        # "allow" | "deny"
    level: str         # "existence" | "summary" | "verbatim"
    selector: SelectorNode


@dataclass(frozen=True, slots=True)
class ProtocolDecl(Node):
    beneficiary: str
    rules: tuple[PermissionRule, ...]


@dataclass(frozen=True, slots=True)
class ReleaseStmt(Node):
    title: str
    beneficiary: str
    operator: str
    release_date: str  # ISO text; validated by the interpreter


@dataclass(frozen=True, slots=True)
class CustodyStmt(Node):
    successor: str
    days: int


@dataclass(frozen=True, slots=True)
class DefaultModeStmt(Node):
    mode: str


@dataclass(frozen=True, slots=True)
class CheckInStmt(Node):
    """require check in every N days  — the owner's proof-of-life interval."""
    days: int


Statement = ProtocolDecl | ReleaseStmt | CustodyStmt | DefaultModeStmt | CheckInStmt


@dataclass(frozen=True, slots=True)
class Program(Node):
    statements: tuple[Statement, ...]

    def to_dict(self) -> dict:
        return {"node": "Program", "statements": [s.to_dict() for s in self.statements]}
