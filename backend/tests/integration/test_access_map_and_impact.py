"""Access map with time travel, policy impact analysis, and the static analyzer."""

from app.policy_language.analysis import analyze
from app.policy_language.compiler.compiler import SAMPLE_POLICY
from app.policy_language.parser.parser import parse
from tests.conftest import login


def _matrix(client, h, on=None):
    r = client.get("/api/authorization/matrix", params={"on": on} if on else {}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def _letter_id(m):
    return next(e["id"] for e in m["entries"] if e["entry_type"] == "letter")


def test_access_map_time_travel_opens_the_letter_on_its_release_date(client):
    h = login(client, "owner")
    before = _matrix(client, h, "2040-04-30")
    after = _matrix(client, h, "2040-05-01")
    letter = _letter_id(before)
    assert letter not in before["cells"]["maria"]               # sealed: not even existence
    assert after["cells"]["maria"][letter] == "verbatim"        # released
    assert before["cells"]["jose"] == {} and after["cells"]["jose"] == {}  # deny by default
    assert any("opens for maria" in m["label"] and m["date"] == "2040-05-01" for m in after["milestones"])


def test_time_travel_is_preview_only(client):
    """Previewing a future date must not change what Maria can actually access."""
    owner = login(client, "owner")
    letter = _letter_id(_matrix(client, owner, "2040-05-01"))
    maria = login(client, "maria")
    r = client.get(f"/api/portal/entries/{letter}", headers=maria)
    assert r.status_code == 404


def test_explain_accepts_a_preview_date(client):
    h = login(client, "owner")
    letter = _letter_id(_matrix(client, h))
    early = client.get("/api/authorization/explain", headers=h,
                       params={"beneficiary": "maria", "entry_id": letter, "level": "verbatim", "on": "2040-04-30"}).json()
    late = client.get("/api/authorization/explain", headers=h,
                      params={"beneficiary": "maria", "entry_id": letter, "level": "verbatim", "on": "2040-05-01"}).json()
    assert early["decision"] == "deny" and late["decision"] == "allow"


def test_bad_preview_date_is_rejected(client):
    h = login(client, "owner")
    assert client.get("/api/authorization/matrix", params={"on": "2040-13-01"}, headers=h).status_code == 422
    assert client.get("/api/authorization/matrix", params={"on": "3000-01-01"}, headers=h).status_code == 422


def test_matrix_is_owner_only(client):
    assert client.get("/api/authorization/matrix", headers=login(client, "maria")).status_code == 403


def test_impact_of_a_denial_without_activating(client):
    h = login(client, "owner")
    draft = SAMPLE_POLICY.replace(
        '  may read summary of entries tagged "family"\n',
        '  may read summary of entries tagged "family"\n  may not read summary of entries tagged "celebration"\n')
    r = client.post("/api/policies/impact", json={"source": draft}, headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["lost"] >= 1 and body["gained"] == 0
    grad = next(c for c in body["changes"] if c["title"] == "Maria's graduation")
    assert (grad["beneficiary"], grad["before"], grad["after"]) == ("maria", "summary", "existence")
    # nothing was activated
    assert client.get("/api/policies", headers=h).json()["active"]["version"] == 1


def test_impact_of_an_identical_policy_is_empty(client):
    h = login(client, "owner")
    body = client.post("/api/policies/impact", json={"source": SAMPLE_POLICY}, headers=h).json()
    assert body["changes"] == []


def test_impact_rejects_invalid_policy(client):
    h = login(client, "owner")
    r = client.post("/api/policies/impact", json={"source": "protocol maria\n  may see existence of all entries\n"}, headers=h)
    assert r.status_code == 422 and r.json()["error"]["location"]["line"] == 1


# ------------------------------------------------------------------ static analysis (pure)
def _codes(src, registered=("maria", "jose", "adam_jr"), today=None):
    return [(d.code, d.line) for d in analyze(parse(src), registered, today)]


def test_analyzer_redundant_duplicate_and_overridden_rules():
    src = ("protocol maria:\n"
           "  may read summary of entries tagged \"family\"\n"      # 2: redundant (line 3 is higher)
           "  may read verbatim of entries tagged \"family\"\n"     # 3: limited by line 5
           "  may read verbatim of entries tagged \"family\"\n"     # 4: duplicate of 3
           "  may not read summary of all entries\n")               # 5
    codes = _codes(src, registered=("maria",))
    assert ("W002", 2) in codes and ("W001", 4) in codes and ("W003", 3) in codes


def test_analyzer_rule_that_never_takes_effect():
    src = "protocol maria:\n  may read summary of all entries\n  may not see existence of all entries\n"
    diags = analyze(parse(src), ["maria"])
    w3 = next(d for d in diags if d.code == "W003")
    assert w3.line == 2 and "Never takes effect" in w3.message


def test_analyzer_beneficiary_without_access_and_past_release():
    from datetime import date
    codes = _codes(SAMPLE_POLICY, today=date(2041, 1, 1))
    assert ("W004", 1) in codes                              # jose gets nothing
    assert any(c == "W005" for c, _ in codes)                # 2040-05-01 already passed
    msgs = [d.message for d in analyze(parse(SAMPLE_POLICY), ["maria", "jose", "adam_jr"])]
    assert any(m.startswith("jose ") for m in msgs) and not any(m.startswith("adam_jr ") for m in msgs)


def test_validate_returns_diagnostics(client):
    h = login(client, "owner")
    r = client.post("/api/policies/validate", json={"source": SAMPLE_POLICY}, headers=h).json()
    assert any(d["code"] == "W004" for d in r["diagnostics"])
