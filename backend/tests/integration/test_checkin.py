"""Proof-of-life check-ins: a new policy statement, compiled to Prolog, decided by checkin_status/4."""

from datetime import date

from app.policy_language.compiler.compiler import SAMPLE_POLICY, compile_policy
from app.policy_language.parser.parser import parse
from app.exceptions import PolicySyntaxError
from tests.conftest import login, set_date

POLICY = SAMPLE_POLICY + "\nrequire check in every 30 days\n"


def test_checkin_statement_compiles_to_a_prolog_fact():
    cp = compile_policy(POLICY, ["maria", "jose", "adam_jr"])
    assert "checkin_interval(30)." in cp.facts
    assert any(s["type"] == "checkin" and s["days"] == 30 for s in cp.ir.summary())


def test_checkin_statement_errors_have_positions():
    import pytest
    with pytest.raises(PolicySyntaxError) as e:
        parse("require check in every thirty days\n")
    assert e.value.line == 1
    with pytest.raises(PolicySyntaxError):
        compile_policy("require check in every 0 days\n", [])
    with pytest.raises(PolicySyntaxError):
        compile_policy("require check in every 7 days\nrequire check in every 9 days\n", [])


def test_checkin_lifecycle(client):
    owner = login(client, "owner")
    assert client.get("/api/owner/dashboard", headers=owner).json()["checkin"]["status"] == "not_required"

    assert client.post("/api/policies/activate", json={"source": POLICY}, headers=owner).status_code == 201
    set_date(client, date(2030, 1, 1))
    assert client.get("/api/owner/dashboard", headers=owner).json()["checkin"]["status"] == "never"

    r = client.post("/api/owner/check-in", headers=owner)
    assert r.status_code == 200
    ck = r.json()["checkin"]
    assert ck["status"] == "ok" and ck["due_on"] == "2030-01-31"

    set_date(client, date(2030, 1, 29))
    assert client.get("/api/owner/dashboard", headers=owner).json()["checkin"]["status"] == "due_soon"
    set_date(client, date(2030, 2, 5))
    assert client.get("/api/owner/dashboard", headers=owner).json()["checkin"]["status"] == "overdue"

    admin = login(client, "admin")
    row = next(o for o in client.get("/api/admin/overview", headers=admin).json()["owners"] if o["handle"] == "adam_santos")
    assert row["checkin"]["status"] == "overdue"

    # an overdue check-in never releases anything by itself
    maria = login(client, "maria")
    assert client.post("/api/assistant/ask", json={"question": "Show me the letter to my daughter."},
                       headers=maria).json()["kind"] == "no_record"
    set_date(client, None)


def test_validate_returns_lexer_tokens(client):
    r = client.post("/api/policies/validate", json={"source": "require check in every 30 days\n"},
                    headers=login(client, "owner")).json()
    types = [t["type"] for t in r["tokens"]]
    assert types[:6] == ["KEYWORD", "KEYWORD", "KEYWORD", "KEYWORD", "INTEGER", "KEYWORD"]
    assert types[-1] == "EOF" and "NEWLINE" in types
