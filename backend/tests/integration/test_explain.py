"""The 'Why?' feature: Prolog's proof trace for one access decision."""
from datetime import date

from tests.conftest import login, set_date


def _entry_id(client, h, title):
    entries = client.get("/api/entries", headers=h).json()
    items = entries["entries"] if isinstance(entries, dict) else entries
    return next(e["id"] for e in items if e["title"] == title)


def _explain(client, h, who, eid, level):
    r = client.get("/api/authorization/explain",
                   params={"beneficiary": who, "entry_id": eid, "level": level}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def test_allow_cites_the_policy_line(client):
    h = login(client, "owner")
    eid = _entry_id(client, h, "Christmas at Lola's house")
    out = _explain(client, h, "maria", eid, "summary")
    assert out["decision"] == "allow"
    grant = next(s for s in out["steps"] if s["step"] == "grant")
    assert grant["ok"] and grant["line"] == 3
    assert grant["source"] == 'may read summary of entries tagged "family"'


def test_sealed_letter_explained_then_released(client):
    h = login(client, "owner")
    eid = _entry_id(client, h, "To my daughter")
    set_date(client, date(2040, 4, 30))
    out = _explain(client, h, "maria", eid, "verbatim")
    assert out["decision"] == "deny"
    kinds = {s["step"] for s in out["steps"]}
    assert {"release_pending", "sealed"} <= kinds
    set_date(client, date(2040, 5, 1))
    out = _explain(client, h, "maria", eid, "verbatim")
    assert out["decision"] == "allow"
    rel = next(s for s in out["steps"] if s["step"] == "release")
    assert rel["source"].startswith('release letter "To my daughter" to maria')


def test_no_protocol_is_deny_by_default(client):
    h = login(client, "owner")
    eid = _entry_id(client, h, "Christmas at Lola's house")
    out = _explain(client, h, "jose", eid, "existence")
    assert out["decision"] == "deny"
    assert any(s["step"] == "no_grant" for s in out["steps"])


def test_explanation_matches_the_access_map(client):
    """For every entry and level, the explanation's decision equals the real Prolog decision."""
    h = login(client, "owner")
    rank = {"existence": 1, "summary": 2, "verbatim": 3}
    preview = client.get("/api/authorization/preview", params={"beneficiary": "maria"}, headers=h).json()
    allowed = {e["id"]: rank[e["level"]] for e in preview["entries"]}
    entries = client.get("/api/entries", headers=h).json()
    items = entries["entries"] if isinstance(entries, dict) else entries
    for e in items:
        for level, r in rank.items():
            out = _explain(client, h, "maria", e["id"], level)
            assert (out["decision"] == "allow") == (allowed.get(e["id"], 0) >= r), (e["title"], level)


def test_beneficiary_cannot_call_explain(client):
    h = login(client, "maria")
    r = client.get("/api/authorization/explain",
                   params={"beneficiary": "maria", "entry_id": "x", "level": "summary"}, headers=h)
    assert r.status_code in (401, 403)



def test_policy_compiled_before_provenance_still_explains_lines(client, monkeypatch):
    """The live database has a policy compiled before policy_line/2 existed (versions are immutable)."""
    from types import SimpleNamespace

    from app.services import authorization_service as authz
    real = authz.active_policy

    def old_style(db, owner_id):
        pv = real(db, owner_id)
        stripped = "".join(ln + "\n" for ln in pv.compiled_facts.splitlines() if not ln.startswith("policy_line("))
        return SimpleNamespace(source=pv.source, compiled_facts=stripped, version=pv.version, frozen=pv.frozen)

    monkeypatch.setattr(authz, "active_policy", old_style)
    h = login(client, "owner")
    eid = _entry_id(client, h, "Christmas at Lola's house")
    grant = next(s for s in _explain(client, h, "maria", eid, "summary")["steps"] if s["step"] == "grant")
    assert grant["line"] == 3
