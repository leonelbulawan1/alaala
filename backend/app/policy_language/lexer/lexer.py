"""Component 5 — Legacy Policy Language: lexer.

Hand-written, single-pass scanner. Produces a list of ``Token`` objects with
1-based line and column numbers. Indentation is significant inside a
``protocol`` block and is turned into INDENT / DEDENT tokens (Python style).
Comments start with ``#`` and run to end of line. Blank lines are ignored.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from app.exceptions import PolicySyntaxError


class T(str, Enum):
    KEYWORD = "KEYWORD"
    IDENT = "IDENT"
    STRING = "STRING"
    DATE = "DATE"
    INTEGER = "INTEGER"
    OP = "OP"
    COLON = "COLON"
    NEWLINE = "NEWLINE"
    INDENT = "INDENT"
    DEDENT = "DEDENT"
    EOF = "EOF"


KEYWORDS = frozenset({
    "protocol", "may", "not", "see", "existence", "of", "read", "summary", "verbatim",
    "full", "text", "entries", "mentioning", "tagged", "about", "all",
    "release", "letter", "to", "when", "date",
    "transfer", "custody", "if", "trustee", "unavailable", "for", "days",
    "default", "writing", "mode",
    "require", "check", "in", "every",
})

OPERATORS = (">=", "<=", "==", "!=", ">", "<", "=")


@dataclass(frozen=True, slots=True)
class Token:
    type: T
    value: str
    line: int
    column: int

    def is_kw(self, word: str) -> bool:
        return self.type is T.KEYWORD and self.value == word

    def __repr__(self) -> str:
        return f"{self.type.value}({self.value!r})@{self.line}:{self.column}"


def _is_ident_start(c: str) -> bool:
    return c.isascii() and (c.isalpha() or c == "_")


def _is_ident_char(c: str) -> bool:
    return c.isascii() and (c.isalnum() or c == "_")


class Lexer:
    def __init__(self, source: str):
        self.source = source.replace("\r\n", "\n").replace("\r", "\n")
        self.tokens: list[Token] = []

    def tokenize(self) -> list[Token]:
        indents = [0]
        lines = self.source.split("\n")
        for lineno, raw in enumerate(lines, start=1):
            stripped = raw.lstrip(" ")
            if "\t" in raw[: len(raw) - len(stripped)] or raw.startswith("\t"):
                raise PolicySyntaxError("Tabs are not allowed for indentation; use spaces", lineno, 1)
            if not stripped or stripped.startswith("#"):
                continue
            indent = len(raw) - len(stripped)
            if indent > indents[-1]:
                indents.append(indent)
                self.tokens.append(Token(T.INDENT, "", lineno, 1))
            else:
                while indent < indents[-1]:
                    indents.pop()
                    self.tokens.append(Token(T.DEDENT, "", lineno, 1))
                if indent != indents[-1]:
                    raise PolicySyntaxError("Inconsistent indentation", lineno, indent + 1)
            self._scan_line(raw, lineno, indent)
            self.tokens.append(Token(T.NEWLINE, "\\n", lineno, len(raw) + 1))
        last = len(lines)
        while len(indents) > 1:
            indents.pop()
            self.tokens.append(Token(T.DEDENT, "", last, 1))
        self.tokens.append(Token(T.EOF, "", last + 1, 1))
        return self.tokens

    def _scan_line(self, line: str, lineno: int, start: int) -> None:
        i = start
        n = len(line)
        while i < n:
            c = line[i]
            col = i + 1
            if c == " ":
                i += 1
            elif c == "#":
                return
            elif c == '"':
                j = i + 1
                buf = []
                while j < n and line[j] != '"':
                    if line[j] == "\\" and j + 1 < n and line[j + 1] in '"\\':
                        buf.append(line[j + 1])
                        j += 2
                    else:
                        buf.append(line[j])
                        j += 1
                if j >= n:
                    raise PolicySyntaxError("Unterminated string literal", lineno, col)
                value = "".join(buf)
                if not value.strip():
                    raise PolicySyntaxError("Empty string literal", lineno, col)
                self.tokens.append(Token(T.STRING, value, lineno, col))
                i = j + 1
            elif c.isdigit():
                j = i
                while j < n and (line[j].isdigit() or line[j] == "-"):
                    j += 1
                if j < n and _is_ident_char(line[j]):
                    raise PolicySyntaxError(f"Invalid token '{line[i:j + 1]}'", lineno, col)
                text = line[i:j]
                if text.isdigit():
                    self.tokens.append(Token(T.INTEGER, text, lineno, col))
                elif (len(text) == 10 and text[4] == "-" and text[7] == "-"
                      and text[:4].isdigit() and text[5:7].isdigit() and text[8:].isdigit()):
                    self.tokens.append(Token(T.DATE, text, lineno, col))
                else:
                    raise PolicySyntaxError(
                        f"Invalid number or date '{text}' (dates must be YYYY-MM-DD)", lineno, col)
                i = j
            elif _is_ident_start(c):
                j = i
                while j < n and _is_ident_char(line[j]):
                    j += 1
                word = line[i:j]
                kind = T.KEYWORD if word in KEYWORDS else T.IDENT
                self.tokens.append(Token(kind, word, lineno, col))
                i = j
            elif c == ":":
                self.tokens.append(Token(T.COLON, ":", lineno, col))
                i += 1
            else:
                for op in OPERATORS:
                    if line.startswith(op, i):
                        self.tokens.append(Token(T.OP, op, lineno, col))
                        i += len(op)
                        break
                else:
                    raise PolicySyntaxError(f"Unexpected character '{c}'", lineno, col)


def tokenize(source: str) -> list[Token]:
    return Lexer(source).tokenize()
