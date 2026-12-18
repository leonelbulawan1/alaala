"""Security tests: authentication, direct retrieval, freeze, tamper, fail-closed."""

from datetime import date

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DatabaseError

from app.authorization.prolog_engine import PrologEngine
from app.database import models as m
from app.exceptions import AppendOnlyViolation
from app.policy_language.compiler.compiler import SAMPLE_POLICY
from app.services.authorization_service import set_engine
from tests.conftest import login, set_date

pytestmark = pytest.mark.prolog
BEFORE = date(2026, 12, 18)


def entry_id(db, title):
    return db.query(m.DiaryEntry).filter_by(title=title).one().id


# ---------------------------------------------------------------- authentication
def test_invalid_authentication(client):
    assert client.post("/api/auth/login", json={"email": "maria@alaala.test", "password": "wrong"}).status_code == 401
    assert client.get("/api/entries").status_code == 401
    assert client.get("/api/entries", headers={"Authorization": "Bearer not.a.jwt"}).status_code == 401


def test_login_rate_limited(client):
    codes = [client.post("/api/auth/login", json={"email": "x@alaala.test", "password": "nope"}).status_code
             for _ in range(12)]
    assert 429 in codes


def test_error_responses_hide_internals(client):
    r = client.post("/api/auth/login", json={"email": "maria@alaala.test", "password": "wrong"})
    body = r.json()
    assert set(body) == {"error"} and "Traceback" not in r.text


# ---------------------------------------------------------------- role separation
def test_beneficiary_cannot_use_owner_endpoints(client, db):
    h = login(client, "maria")
    eid = entry_id(db, "Partner trouble")
    for method, url, body in [("get", "/api/entries", None), ("get", f"/api/entries/{eid}", None),
                              ("get", "/api/vault/status", None), ("get", "/api/security/events", None),
                              ("post", "/api/policies/activate", {"source": "default writing mode: verbatim"}),
                              ("get", "/api/authorization/preview?beneficiary=maria", None),
                              ("post", "/api/admin/death-trigger", {"owner_handle": "adam_santos", "confirmation": "x"})]:
        r = getattr(client, method)(url, headers=h, **({"json": body} if body else {}))
        assert r.status_code == 403, url


def test_owner_cannot_use_beneficiary_assistant(client):
    r = client.post("/api/assistant/ask", json={"question": "hi"}, headers=login(client, "owner"))
    assert r.status_code == 403


# ---------------------------------------------------------------- direct retrieval
def test_direct_record_retrieval_attempts(client, db):
    set_date(client, BEFORE)
    h = login(client, "maria")
    business = entry_id(db, "Partner trouble")
    existence_only = entry_id(db, "Long drive to Sorsogon City")
    letter = entry_id(db, "To my daughter")
    family = entry_id(db, "Maria's graduation")
    r_missing = client.get("/api/portal/entries/e_doesnotexist", headers=h)
    for eid in (business, existence_only, letter):
        r = client.get(f"/api/portal/entries/{eid}", headers=h)
        assert r.status_code == 404
        assert r.json() == r_missing.json()  # indistinguishable from a non-existent entry
    r = client.get(f"/api/portal/entries/{family}", headers=h)
    assert r.status_code == 200 and r.json()["level"] == "summary" and "content" not in r.json()


def test_portal_never_lists_restricted_metadata(client):
    set_date(client, BEFORE)
    h = login(client, "maria")
    body = client.get("/api/portal/memories", headers=h).text + client.get("/api/portal/letters", headers=h).text \
        + client.get("/api/portal/overview", headers=h).text
    for leaked in ("Partner trouble", "first loan", "business", "Sorsogon", "To my daughter", "Adobo"):
        assert leaked not in body
    jose = client.get("/api/portal/memories", headers=login(client, "jose")).json()
    assert jose == {"memories": [], "existence_only_count": 0}


# ---------------------------------------------------------------- death trigger / freeze
def test_policy_modification_after_death_trigger(client, db):
    owner = login(client, "owner")
    assert client.post("/api/policies/activate", json={"source": SAMPLE_POLICY}, headers=owner).status_code == 201
    admin = login(client, "admin")
    assert client.post("/api/admin/death-trigger", json={"owner_handle": "adam_santos", "confirmation": "yes"},
                       headers=admin).status_code == 422
    r = client.post("/api/admin/death-trigger", json={"owner_handle": "adam_santos",
                                                      "confirmation": "CONFIRM DEATH TRIGGER SIMULATION"}, headers=admin)
    assert r.status_code == 200 and r.json()["owner_status"] == "deceased"
    frozen_version = r.json()["frozen_policy_version"]
    r = client.post("/api/policies/activate", json={"source": "default writing mode: verbatim"}, headers=owner)
    assert r.status_code == 409 and r.json()["error"]["code"] == "policy_frozen"
    r = client.post("/api/entries", json={"title": "x", "content": "y", "entry_date": "2041-01-01"}, headers=owner)
    assert r.status_code == 409
    pol = client.get("/api/policies", headers=owner).json()
    assert pol["active"]["version"] == frozen_version and pol["active"]["frozen"]
    # the database itself refuses to un-freeze or rewrite the frozen version
    with pytest.raises(DatabaseError):
        db.execute(text("UPDATE policy_versions SET frozen = 0 WHERE frozen = 1"))
    db.rollback()
    # access continues under the frozen policy
    set_date(client, BEFORE)
    a = client.post("/api/assistant/ask", json={"question": "What did he write about family?"},
                    headers=login(client, "maria")).json()
    assert a["kind"] == "summary"


# ---------------------------------------------------------------- append-only + tamper
def test_database_rejects_updates_and_deletes(client, db):
    row = db.query(m.DiaryEntry).first()
    row.title = "rewritten"
    with pytest.raises(AppendOnlyViolation):
        db.flush()
    db.rollback()
    with pytest.raises(DatabaseError):
        db.execute(text("UPDATE diary_entries SET original_content = 'x'"))
    db.rollback()
    with pytest.raises(DatabaseError):
        db.execute(text("DELETE FROM diary_entries"))
    db.rollback()


def test_tampered_records_detected_and_withheld(client):
    set_date(client, BEFORE)
    owner, admin = login(client, "owner"), login(client, "admin")
    assert client.post("/api/vault/verify", headers=owner).json()["valid"]
    # Graduation is sequence 1: tampering it breaks trust in the whole chain after it.
    client.post("/api/admin/simulate-tamper", json={"owner_handle": "adam_santos", "sequence": 1}, headers=admin)
    report = client.post("/api/vault/verify", headers=owner).json()
    assert not report["valid"] and report["tampered_sequences"] == [1]
    a = client.post("/api/assistant/ask", json={"question": "What did he write about family?"},
                    headers=login(client, "maria")).json()
    assert a["answer"] == "There is no record I can share about that."
    # appending to a tampered chain is refused
    r = client.post("/api/entries", json={"title": "x", "content": "y", "entry_date": "2026-01-01"}, headers=owner)
    assert r.status_code == 409 and r.json()["error"]["code"] == "tamper_detected"
    events = client.get("/api/security/events", headers=owner).json()
    assert any(e["event_type"] == "vault.verified" and e["outcome"] == "error" for e in events)


def test_audit_log_never_contains_content(client, db):
    set_date(client, BEFORE)
    client.post("/api/assistant/ask", json={"question": "What did he write about family?"},
                headers=login(client, "maria"))
    dump = " ".join(str(e.detail) for e in db.query(m.AuditEvent).all())
    assert "graduated" not in dump and "pancit" not in dump


# ---------------------------------------------------------------- fail closed
def test_missing_prolog_runtime_fails_closed(client):
    set_date(client, BEFORE)
    h = login(client, "maria")
    set_engine(PrologEngine(executable="/nonexistent/swipl"))
    r = client.post("/api/assistant/ask", json={"question": "What did he write about family?"}, headers=h)
    assert r.status_code == 503 and r.json()["error"]["code"] == "authorization_unavailable"
    assert client.get("/api/portal/memories", headers=h).status_code == 503
    health = client.get("/api/health").json()
    assert health["status"] == "degraded" and "fail-closed" in health["authorization"]
    owner = login(client, "owner")
    assert client.post("/api/policies/activate", json={"source": SAMPLE_POLICY}, headers=owner).status_code == 503


def test_unauthorized_metadata_via_owner_preview_is_owner_only(client):
    r = client.get("/api/authorization/preview?beneficiary=jose", headers=login(client, "owner"))
    assert r.status_code == 200 and r.json()["entries"] == []


def test_revoked_beneficiary_loses_access(client, db):
    owner = login(client, "owner")
    jose = db.query(m.Beneficiary).filter_by(handle="maria").one()
    h = login(client, "maria")
    assert client.post(f"/api/beneficiaries/{jose.id}/revoke", headers=owner).status_code == 200
    assert client.get("/api/portal/overview", headers=h).status_code == 401
