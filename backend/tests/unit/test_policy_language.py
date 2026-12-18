"""Component 5 — lexer, recursive-descent parser, interpreter and compiler tests."""

import pytest

from app.exceptions import PolicySemanticError, PolicySyntaxError
from app.policy_language.ast.nodes import CustodyStmt, DefaultModeStmt, ProtocolDecl, ReleaseStmt
from app.policy_language.compiler.compiler import SAMPLE_POLICY, compile_policy
from app.policy_language.lexer.lexer import T, tokenize
from app.policy_language.parser.parser import Parser, parse

REG = ["maria", "adam_jr", "jose"]


# ------------------------------------------------------------------ lexer
def test_lexer_valid_tokens():
    toks = tokenize('release letter "To my daughter" to maria\nwhen date >= 2040-05-01 # comment\n')
    kinds = [(t.type, t.value) for t in toks if t.type not in (T.NEWLINE, T.EOF)]
    assert kinds == [(T.KEYWORD, "release"), (T.KEYWORD, "letter"), (T.STRING, "To my daughter"),
                     (T.KEYWORD, "to"), (T.IDENT, "maria"), (T.KEYWORD, "when"), (T.KEYWORD, "date"),
                     (T.OP, ">="), (T.DATE, "2040-05-01")]
    assert toks[2].line == 1 and toks[2].column == 16


def test_lexer_integers_colon_indent():
    toks = tokenize("protocol maria:\n  may see existence of all entries\ntransfer custody to adam_jr if trustee unavailable for 90 days")
    types = [t.type for t in toks]
    assert T.COLON in types and T.INDENT in types and T.DEDENT in types
    assert any(t.type is T.INTEGER and t.value == "90" for t in toks)


@pytest.mark.parametrize("src,msg", [
    ("protocol maria; ", "Unexpected character ';'"),
    ('release letter "unterminated', "Unterminated string"),
    ("release letter \"x\" to maria when date >= 2040-5-1", "Invalid number or date"),
    ("transfer custody to adam_jr if trustee unavailable for 90days", "Invalid token"),
    ("protocol maria:\n\tmay see existence of all entries", "Tabs"),
    ('release letter "" to maria', "Empty string"),
])
def test_lexer_invalid(src, msg):
    with pytest.raises(PolicySyntaxError) as exc:
        tokenize(src)
    assert msg in str(exc.value)
    assert exc.value.line is not None


# ------------------------------------------------------------------ parser
def test_parse_sample_policy():
    prog = parse(SAMPLE_POLICY)
    kinds = [type(s) for s in prog.statements]
    assert kinds == [ProtocolDecl, ReleaseStmt, CustodyStmt, DefaultModeStmt]
    proto = prog.statements[0]
    assert proto.beneficiary == "maria"
    assert [(r.effect, r.level, r.selector.kind, r.selector.value) for r in proto.rules] == [
        ("allow", "existence", "mentioning", "maria"), ("allow", "summary", "tagged", "family")]
    rel = prog.statements[1]
    assert (rel.title, rel.beneficiary, rel.release_date) == ("To my daughter", "maria", "2040-05-01")
    assert prog.statements[2].days == 90 and prog.statements[3].mode == "light_fix"


def test_parse_variants():
    src = """# family access
protocol jose:
  may read full text of entries tagged "recipes"
  may read verbatim of entries about "travel"
  may not read summary of entries tagged "business"
  may see existence of all entries
release letter "Para kay Jose" to jose
  when date >= 2030-01-01
transfer custody to adam_jr if trustee unavailable for 30 days
default writing mode: verbatim
"""
    prog = parse(src)
    levels = [(r.effect, r.level) for r in prog.statements[0].rules]
    assert levels == [("allow", "verbatim"), ("allow", "verbatim"), ("deny", "summary"), ("allow", "existence")]
    assert prog.statements[1].release_date == "2030-01-01"
    assert prog.statements[3].mode == "verbatim"


def test_recursive_descent_methods_exist_per_nonterminal():
    for name in ("parse_program", "parse_statement", "parse_protocol", "parse_rule_line",
                 "parse_permission", "parse_selector", "parse_release", "parse_custody",
                 "parse_default_mode"):
        assert callable(getattr(Parser, name))


@pytest.mark.parametrize("src,line,fragment", [
    ("protocol maria\n  may see existence of all entries", 1, "':' after the protocol name"),
    ("protocol maria:\nmay see existence of all entries", 2, "indented 'may' rule"),
    ("protocol maria:\n  may see summary of all entries", 2, "'existence'"),
    ("protocol maria:\n  may read everything", 2, "'summary', 'verbatim' or 'full text'"),
    ("protocol maria:\n  may read summary of entries tagged family", 2, "quoted tag"),
    ('release letter "x" to maria\nwhen date > 2040-05-01', 2, "must use '>='"),
    ("transfer custody to adam_jr\nif trustee unavailable for ninety days", 2, "number of days"),
    ("default writing mode light_fix", 1, "':' after 'default writing mode'"),
    ("grant everything to maria", 1, "Unknown statement"),
    ("protocol summary:\n  may see existence of all entries", 1, "reserved word"),
    ("", 1, "empty"),
    ("protocol maria:\n  may see existence of all entries extra", 2, "end of line"),
])
def test_parser_errors_have_locations(src, line, fragment):
    with pytest.raises(PolicySyntaxError) as exc:
        parse(src)
    assert exc.value.line == line
    assert fragment in exc.value.message


def test_parser_never_silently_drops_lines():
    # A malformed last line must reject the WHOLE program.
    src = SAMPLE_POLICY + "\nmay read verbatim of all entries\n"
    with pytest.raises(PolicySyntaxError):
        compile_policy(src, REG)


# ------------------------------------------------------------------ interpreter
@pytest.mark.parametrize("src,fragment", [
    ("protocol ghost:\n  may see existence of all entries", "not a registered beneficiary"),
    ('release letter "x" to maria\nwhen date >= 2040-02-30', "not a real calendar date"),
    ("default writing mode: shakespeare", "Unknown writing mode"),
    ("transfer custody to adam_jr if trustee unavailable for 0 days", "between 1 and 3650"),
    ("protocol maria:\n  may see existence of all entries\nprotocol maria:\n  may see existence of all entries",
     "Duplicate protocol"),
    ("default writing mode: review\ndefault writing mode: verbatim", "declared twice"),
])
def test_semantic_errors(src, fragment):
    with pytest.raises(PolicySemanticError) as exc:
        compile_policy(src, REG)
    assert fragment in exc.value.message
    assert isinstance(exc.value, PolicySyntaxError)  # handout exception type


def test_conflict_warning():
    cp = compile_policy('protocol maria:\n  may read summary of entries tagged "x"\n'
                        '  may not read summary of entries tagged "x"\n', REG)
    assert cp.ir.warnings and "denial wins" in cp.ir.warnings[0]


# ------------------------------------------------------------------ compiler
def test_compile_sample_to_prolog_facts():
    cp = compile_policy(SAMPLE_POLICY, REG)
    assert cp.facts.splitlines()[1:] == [
        "protocol('maria').",
        "allow('maria', existence, mentioning('maria')).",
        "allow('maria', summary, tagged('family')).",
        "release('To my daughter', 'maria', date(2040,5,1)).",
        "custody_transfer('adam_jr', 90).",
        "default_writing_mode(light_fix).",
        # provenance: the source line each rule came from (used by explain/6)
        "policy_line(allow('maria', existence, mentioning('maria')), 2).",
        "policy_line(allow('maria', summary, tagged('family')), 3).",
        "policy_line(release('To my daughter', 'maria', date(2040,5,1)), 5).",
    ]
    assert len(cp.source_hash) == 64
    assert [s["type"] for s in cp.ir.summary()] == ["protocol", "release", "custody", "default_writing_mode"]


def test_compiler_escapes_quotes():
    cp = compile_policy('release letter "Dad\'s \\"last\\" note" to maria\nwhen date >= 2040-05-01', REG)
    assert "release('Dad\\'s \"last\" note', 'maria', date(2040,5,1))." in cp.facts


def test_deny_compiles():
    cp = compile_policy('protocol maria:\n  may not see existence of entries tagged "business"\n', REG)
    assert "deny('maria', existence, tagged('business'))." in cp.facts
