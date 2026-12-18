# Legacy Policy Language — Specification

The Legacy Policy Language (LPL) lets a diary owner write access instructions in near-English. Source text goes
through four stages, each in its own module under `backend/app/policy_language/`:

```
source ──lexer──▶ tokens ──recursive-descent parser──▶ AST ──interpreter──▶ PolicyIR ──compiler──▶ Prolog facts
```

## 1. Lexical structure (tokens)

| Token | Definition | Examples |
|---|---|---|
| `KEYWORD` | one of the reserved words below | `protocol`, `may`, `release` |
| `IDENT` | `letter_or_underscore { letter | digit | "_" }` (ASCII) that is not a keyword | `maria`, `adam_jr`, `light_fix` |
| `STRING` | `'"' { any character except '"' , or the escapes \" \\ } '"'`, non-empty, single line | `"family"`, `"To my daughter"` |
| `DATE` | `digit{4} "-" digit{2} "-" digit{2}` | `2040-05-01` |
| `INTEGER` | `digit { digit }` | `90` |
| `OP` | `>=`  `<=`  `==`  `!=`  `>`  `<`  `=` | `>=` |
| `COLON` | `:` | |
| `NEWLINE` | end of a non-blank line | |
| `INDENT` / `DEDENT` | increase / decrease of leading spaces (Python-style stack) | |
| `EOF` | end of input | |

Reserved words: `protocol may not see existence of read summary verbatim full text entries mentioning tagged about
all release letter to when date transfer custody if trustee unavailable for days default writing mode require check in every`.

Whitespace between tokens is ignored. Blank lines and lines starting with `#` are ignored; `#` starts a comment
anywhere. **Tabs in indentation are rejected.** Every token carries a 1-based line and column.

Lexical errors (`PolicySyntaxError`): unexpected character, unterminated or empty string, malformed date/number
(e.g. `2040-5-1`, `90days`), tab indentation, inconsistent dedent.

## 2. Grammar (EBNF, ISO 14977 style)

```ebnf
program         = { NEWLINE } , statement , { statement } , EOF ;

statement       = protocol_decl
                | release_stmt
                | custody_stmt
                | mode_stmt
                | checkin_stmt ;

(* A. protocol declaration *)
protocol_decl   = "protocol" , IDENT , ":" , NEWLINE ,
                  INDENT , rule_line , { rule_line } , DEDENT ;
rule_line       = "may" , [ "not" ] , permission , selector , NEWLINE ;
permission      = "see" , "existence" , "of"
                | "read" , "summary" , "of"
                | "read" , ( "verbatim" | "full" , "text" ) , "of" ;
selector        = "all" , "entries"
                | "entries" , ( "mentioning" , IDENT
                              | "tagged" , STRING
                              | "about" , STRING ) ;

(* B. date-based release *)
release_stmt    = "release" , "letter" , STRING , "to" , IDENT ,
                  continuation , "when" , "date" , ">=" , DATE , end ;

(* C. custody transfer *)
custody_stmt    = "transfer" , "custody" , "to" , IDENT ,
                  continuation , "if" , "trustee" , "unavailable" , "for" ,
                  INTEGER , "days" , end ;

(* D. default writing mode *)
mode_stmt       = "default" , "writing" , "mode" , ":" , ( IDENT | "verbatim" ) , NEWLINE ;
checkin_stmt    = "require" , "check" , "in" , "every" , INTEGER , "days" , NEWLINE ;   (* proof of life *)

continuation    = [ NEWLINE , [ INDENT ] ] ;   (* the condition may sit on the next line *)
end             = NEWLINE , [ DEDENT ] ;       (* DEDENT iff the continuation was indented *)
```

Terminals are the quoted words and the token classes in §1; non-terminals are the lower-case names above.

### Nonterminal → parser method (recursive descent)

| Non-terminal | Method in `parser/parser.py` |
|---|---|
| `program` | `parse_program` |
| `statement` | `parse_statement` (one-token look-ahead on the first keyword) |
| `protocol_decl` | `parse_protocol` |
| `rule_line` | `parse_rule_line` |
| `permission` | `parse_permission` |
| `selector` | `parse_selector` |
| `release_stmt` | `parse_release` |
| `custody_stmt` | `parse_custody` |
| `mode_stmt` | `parse_default_mode` |
| `checkin_stmt` | `parse_checkin` |
| `continuation` / `end` | `_continuation` / `_end` |

The grammar is LL(1): each alternative starts with a distinct keyword, so the parser decides with one token of
look-ahead and never backtracks. Unknown or out-of-place tokens raise `PolicySyntaxError("Expected … but found …",
line, column)`; nothing is skipped.

## 3. AST

Frozen dataclasses in `ast/nodes.py` (all carry `line`, `column`):

```
Program(statements: tuple[Statement, ...])
ProtocolDecl(beneficiary: str, rules: tuple[PermissionRule, ...])
PermissionRule(effect: "allow"|"deny", level: "existence"|"summary"|"verbatim", selector: SelectorNode)
SelectorNode(kind: "mentioning"|"tagged"|"about"|"all", value: str | None)
ReleaseStmt(title: str, beneficiary: str, operator: ">=", release_date: "YYYY-MM-DD")
CustodyStmt(successor: str, days: int)
DefaultModeStmt(mode: str)
```

`Program.to_dict()` is shown in the policy editor's *Syntax tree* tab and stored in `policy_versions.ast_json`.

## 4. Interpreter (semantic analysis)

`interpreter/interpreter.py` walks the AST and builds a `PolicyIR` of domain objects (`Protocol`, `Grant`,
`ReleaseGrant`, `CustodyRule`). It raises `PolicySemanticError` (a subclass of `PolicySyntaxError`) for:

* a protocol / release / custody target that is not a **registered, active** beneficiary;
* duplicate protocol blocks for one beneficiary;
* impossible calendar dates (`2040-02-30`);
* releasing the same letter title to the same beneficiary twice;
* custody days outside 1–3650; more than one custody statement;
* unknown writing modes; more than one `default writing mode`.

It reports a **warning** (not an error) when a rule is both allowed and denied at the same level — legal, deny wins.

### Semantics

| Statement | Meaning |
|---|---|
| `may see existence of S` | asker may learn that entries matching S exist and how many |
| `may read summary of S` | summary (implies existence) |
| `may read verbatim of S` / `may read full text of S` | original text (implies summary and existence) |
| `may not <level> of S` | explicit denial of that level **and every higher level**; always beats an allow |
| `entries mentioning N` | entries whose extracted names map to beneficiary handle N |
| `entries tagged "T"` | entries the owner tagged T |
| `entries about "T"` | entries whose extracted topics include T |
| `all entries` | every non-letter entry |
| `release letter "T" to B when date >= D` | from D, B may read the letter titled T verbatim; before D the letter is sealed for everyone. Letters are governed **only** by release statements. |
| `transfer custody to B if trustee unavailable for N days` | once the trustee has been recorded unavailable for ≥ N days, B becomes custodian. Custody grants vault-management operations only, never content. |
| `default writing mode: M` | sets the owner's default mode on activation |

Absence of a statement grants nothing (deny by default).

## 5. Prolog compilation

`compiler/compiler.py` emits one fact per IR element:

| LPL | Prolog fact |
|---|---|
| `protocol maria:` | `protocol('maria').` |
| `may see existence of entries mentioning maria` | `allow('maria', existence, mentioning('maria')).` |
| `may read summary of entries tagged "family"` | `allow('maria', summary, tagged('family')).` |
| `may not read summary of entries tagged "business"` | `deny('maria', summary, tagged('business')).` |
| `release letter "To my daughter" to maria when date >= 2040-05-01` | `release('To my daughter', 'maria', date(2040,5,1)).` |
| `transfer custody to adam_jr if trustee unavailable for 90 days` | `custody_transfer('adam_jr', 90).` |
| `default writing mode: light_fix` | `default_writing_mode(light_fix).` |

All user text is emitted as quoted atoms with `\` and `'` escaped, so policy text cannot inject Prolog code.
The compiled text is stored in `policy_versions.compiled_facts` and is **exactly** what the authorization engine
consults next to `prolog/rules/access.pl`.

Activation (`services/policy_service.activate`) is atomic: it first asks Prolog `may_modify_policy/1`, then compiles
(any error aborts before writing), then writes the new version and supersedes the old one in a single transaction.

## 6. Sample programs

### Program 1 — the instructor's sample

```text
protocol maria:
  may see existence of entries mentioning maria
  may read summary of entries tagged "family"

release letter "To my daughter" to maria
when date >= 2040-05-01

transfer custody to adam_jr
if trustee unavailable for 90 days

default writing mode: light_fix
```

### Program 2 — several beneficiaries, explicit denial

```text
# Children see family life; the business stays private.
protocol maria:
  may read summary of entries tagged "family"
  may not see existence of entries tagged "business"

protocol adam_jr:
  may read full text of entries tagged "recipes"
  may read summary of entries about "travel"

release letter "To my son" to adam_jr
  when date >= 2045-01-01

default writing mode: review
```

### Program 3 — minimal and strict

```text
protocol jose:
  may see existence of entries mentioning jose

transfer custody to jose if trustee unavailable for 30 days
default writing mode: verbatim
```

## 7. Valid and invalid examples

Valid:

```text
protocol maria:
  may read verbatim of all entries
  may not read verbatim of entries tagged "health"   # maria still gets summaries of health entries
```

Invalid (all rejected with line and column; see `docs/PARSER_TESTS.md` for the generated list):

```text
protocol maria                                      # missing ':'
protocol maria:
may see existence of all entries                    # rule not indented
  may see summary of all entries                    # 'see' must be followed by 'existence'
  may read summary of entries tagged family         # tag must be quoted
release letter "x" to maria when date > 2040-05-01  # only '>=' is allowed
transfer custody to adam_jr if trustee unavailable for ninety days
default writing mode light_fix                      # missing ':'
protocol summary:                                   # reserved word as a name
release letter "x" to maria when date >= 2040-02-30 # semantic: not a real date
protocol ghost:                                     # semantic: not a registered beneficiary
```


## Language extension: proof of life (`checkin_stmt`)

`require check in every 30 days` was added after the first release, to show how the language grows:
four new reserved words in the lexer, one new EBNF rule, one new parser method (`parse_checkin`), one
semantic check in the interpreter (1–365 days, at most once) and one compiled fact, `checkin_interval(30).`
Prolog's `checkin_status/4` compares it with the owner's last check-in (`last_checkin/1`, from the database)
and answers `ok`, `due_soon`, `overdue`, `never` or `not_required`. An overdue check-in only alerts the trustee
and the administrator; it never releases content and never triggers the death workflow.

## Static analysis

After interpretation, `app/policy_language/analysis.py` runs a warning pass over the AST: W001 duplicate rule,
W002 redundant grant, W003 grant overridden by a denial, W004 registered beneficiary with no access, W005 release
date already passed, I001 verbatim access to all entries.
