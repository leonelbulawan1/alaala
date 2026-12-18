"""Component 5 — Recursive-descent parser for the Legacy Policy Language.

One method per non-terminal of the EBNF in docs/LEGACY_POLICY_EBNF.md::

    program        = { NEWLINE } , { statement } , EOF ;
    statement      = protocol_decl | release_stmt | custody_stmt | mode_stmt | checkin_stmt ;
    protocol_decl  = "protocol" , IDENT , ":" , NEWLINE , INDENT ,
                     rule_line , { rule_line } , DEDENT ;
    rule_line      = "may" , [ "not" ] , permission , selector , NEWLINE ;
    permission     = "see" , "existence" , "of"
                   | "read" , "summary" , "of"
                   | "read" , ( "verbatim" | "full" , "text" ) , "of" ;
    selector       = "all" , "entries"
                   | "entries" , ( "mentioning" , IDENT
                                 | "tagged" , STRING
                                 | "about" , STRING ) ;
    release_stmt   = "release" , "letter" , STRING , "to" , IDENT ,
                     continuation , "when" , "date" , ">=" , DATE , end ;
    custody_stmt   = "transfer" , "custody" , "to" , IDENT ,
                     continuation , "if" , "trustee" , "unavailable" ,
                     "for" , INTEGER , "days" , end ;
    mode_stmt      = "default" , "writing" , "mode" , ":" , IDENT , NEWLINE ;
    checkin_stmt   = "require" , "check" , "in" , "every" , INTEGER , "days" , NEWLINE ;
    continuation   = [ NEWLINE , [ INDENT ] ] ;
    end            = NEWLINE , [ DEDENT ]   (* DEDENT only if continuation was indented *)

The parser never skips or discards tokens it does not understand: any
unexpected token raises :class:`PolicySyntaxError` with its line/column.
"""

from __future__ import annotations

from app.exceptions import PolicySyntaxError
from app.policy_language.ast.nodes import (CheckInStmt, CustodyStmt, DefaultModeStmt, PermissionRule, Program,
                                           ProtocolDecl, ReleaseStmt, SelectorNode, Statement)
from app.policy_language.lexer.lexer import T, Token, tokenize


def _describe(tok: Token) -> str:
    if tok.type is T.EOF:
        return "end of policy"
    if tok.type is T.NEWLINE:
        return "end of line"
    if tok.type in (T.INDENT, T.DEDENT):
        return "a change of indentation"
    if tok.type is T.STRING:
        return f'"{tok.value}"'
    return f"'{tok.value}'"


class Parser:
    def __init__(self, tokens: list[Token]):
        self.tokens = tokens
        self.pos = 0

    # ------------------------------------------------------------ helpers
    @property
    def current(self) -> Token:
        return self.tokens[self.pos]

    def peek(self, offset: int = 1) -> Token:
        return self.tokens[min(self.pos + offset, len(self.tokens) - 1)]

    def advance(self) -> Token:
        tok = self.current
        if tok.type is not T.EOF:
            self.pos += 1
        return tok

    def error(self, expected: str, tok: Token | None = None) -> PolicySyntaxError:
        tok = tok or self.current
        return PolicySyntaxError(f"Expected {expected} but found {_describe(tok)}", tok.line, tok.column)

    def expect(self, ttype: T, expected: str | None = None) -> Token:
        if self.current.type is not ttype:
            raise self.error(expected or ttype.value.lower())
        return self.advance()

    def expect_kw(self, word: str) -> Token:
        if not self.current.is_kw(word):
            raise self.error(f"'{word}'")
        return self.advance()

    def skip_newlines(self) -> None:
        while self.current.type is T.NEWLINE:
            self.advance()

    def identifier(self, what: str) -> Token:
        if self.current.type is T.KEYWORD:
            raise PolicySyntaxError(f"'{self.current.value}' is a reserved word and cannot be used as {what}",
                                    self.current.line, self.current.column)
        return self.expect(T.IDENT, what)

    # ------------------------------------------------------------ grammar
    def parse_program(self) -> Program:
        self.skip_newlines()
        statements: list[Statement] = []
        while self.current.type is not T.EOF:
            statements.append(self.parse_statement())
            self.skip_newlines()
        if not statements:
            raise PolicySyntaxError("The policy is empty", 1, 1)
        return Program(line=1, column=1, statements=tuple(statements))

    def parse_statement(self) -> Statement:
        tok = self.current
        if tok.is_kw("protocol"):
            return self.parse_protocol()
        if tok.is_kw("release"):
            return self.parse_release()
        if tok.is_kw("transfer"):
            return self.parse_custody()
        if tok.is_kw("default"):
            return self.parse_default_mode()
        if tok.is_kw("require"):
            return self.parse_checkin()
        if tok.type is T.INDENT:
            raise PolicySyntaxError("Unexpected indentation", tok.line, tok.column)
        raise PolicySyntaxError(
            f"Unknown statement starting with {_describe(tok)}; expected 'protocol', 'release', "
            f"'transfer', 'default' or 'require'", tok.line, tok.column)

    def parse_protocol(self) -> ProtocolDecl:
        start = self.expect_kw("protocol")
        name = self.identifier("a beneficiary name")
        self.expect(T.COLON, "':' after the protocol name")
        self.expect(T.NEWLINE, "end of line after ':'")
        if self.current.type is not T.INDENT:
            raise self.error("an indented 'may' rule inside the protocol")
        self.advance()
        rules = [self.parse_rule_line()]
        while self.current.type is not T.DEDENT and self.current.type is not T.EOF:
            rules.append(self.parse_rule_line())
        self.expect(T.DEDENT, "end of the protocol block")
        return ProtocolDecl(start.line, start.column, name.value, tuple(rules))

    def parse_rule_line(self) -> PermissionRule:
        start = self.expect_kw("may")
        effect = "allow"
        if self.current.is_kw("not"):
            self.advance()
            effect = "deny"
        level = self.parse_permission()
        selector = self.parse_selector()
        self.expect(T.NEWLINE, "end of line after the rule")
        return PermissionRule(start.line, start.column, effect, level, selector)

    def parse_permission(self) -> str:
        if self.current.is_kw("see"):
            self.advance()
            self.expect_kw("existence")
            self.expect_kw("of")
            return "existence"
        if self.current.is_kw("read"):
            self.advance()
            if self.current.is_kw("summary"):
                self.advance()
                level = "summary"
            elif self.current.is_kw("verbatim"):
                self.advance()
                level = "verbatim"
            elif self.current.is_kw("full"):
                self.advance()
                self.expect_kw("text")
                level = "verbatim"
            else:
                raise self.error("'summary', 'verbatim' or 'full text' after 'read'")
            self.expect_kw("of")
            return level
        raise self.error("'see existence of' or 'read ... of'")

    def parse_selector(self) -> SelectorNode:
        tok = self.current
        if tok.is_kw("all"):
            self.advance()
            self.expect_kw("entries")
            return SelectorNode(tok.line, tok.column, "all", None)
        self.expect_kw("entries")
        kind_tok = self.current
        if kind_tok.is_kw("mentioning"):
            self.advance()
            value = self.identifier("a person's name").value
            return SelectorNode(kind_tok.line, kind_tok.column, "mentioning", value)
        if kind_tok.is_kw("tagged") or kind_tok.is_kw("about"):
            self.advance()
            value = self.expect(T.STRING, 'a quoted tag such as "family"').value
            return SelectorNode(kind_tok.line, kind_tok.column, kind_tok.value, value)
        raise self.error("'mentioning', 'tagged' or 'about' after 'entries'")

    def _continuation(self) -> bool:
        """Optional line break before a statement's condition. Returns True if
        the condition line is indented (an extra DEDENT must close it)."""
        if self.current.type is T.NEWLINE:
            self.advance()
            if self.current.type is T.INDENT:
                self.advance()
                return True
        return False

    def _end(self, indented: bool) -> None:
        self.expect(T.NEWLINE, "end of line")
        if indented:
            self.expect(T.DEDENT, "end of the indented condition")

    def parse_release(self) -> ReleaseStmt:
        start = self.expect_kw("release")
        self.expect_kw("letter")
        title = self.expect(T.STRING, 'the letter title in quotes').value
        self.expect_kw("to")
        who = self.identifier("a beneficiary name").value
        indented = self._continuation()
        self.expect_kw("when")
        self.expect_kw("date")
        op = self.expect(T.OP, "'>='")
        if op.value != ">=":
            raise PolicySyntaxError(f"Release conditions must use '>=' (found '{op.value}')", op.line, op.column)
        when = self.expect(T.DATE, "a date in YYYY-MM-DD form").value
        self._end(indented)
        return ReleaseStmt(start.line, start.column, title, who, op.value, when)

    def parse_custody(self) -> CustodyStmt:
        start = self.expect_kw("transfer")
        self.expect_kw("custody")
        self.expect_kw("to")
        who = self.identifier("a beneficiary name").value
        indented = self._continuation()
        self.expect_kw("if")
        self.expect_kw("trustee")
        self.expect_kw("unavailable")
        self.expect_kw("for")
        days = self.expect(T.INTEGER, "a number of days").value
        self.expect_kw("days")
        self._end(indented)
        return CustodyStmt(start.line, start.column, who, int(days))

    def parse_default_mode(self) -> DefaultModeStmt:
        start = self.expect_kw("default")
        self.expect_kw("writing")
        self.expect_kw("mode")
        self.expect(T.COLON, "':' after 'default writing mode'")
        if self.current.is_kw("verbatim"):
            mode = self.advance().value  # 'verbatim' is also a level keyword
        else:
            mode = self.identifier("a writing mode name").value
        self.expect(T.NEWLINE, "end of line")
        return DefaultModeStmt(start.line, start.column, mode)


    def parse_checkin(self) -> CheckInStmt:
        start = self.expect_kw("require")
        self.expect_kw("check")
        self.expect_kw("in")
        self.expect_kw("every")
        days = self.expect(T.INTEGER, "a number of days").value
        self.expect_kw("days")
        self.expect(T.NEWLINE, "end of line")
        return CheckInStmt(start.line, start.column, int(days))


def parse(source: str) -> Program:
    return Parser(tokenize(source)).parse_program()
