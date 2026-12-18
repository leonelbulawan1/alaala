"""AI tool restrictions, citation validation, provider failure, and owner API flows."""

from datetime import date

import pytest

from app.ai.orchestration import assistant
from app.ai.prompts.system_prompt import NEUTRAL_RESPONSE, build_system_prompt
from app.ai.providers.base import LLMProvider, ModelTurn, ToolCall
from app.ai.providers.factory import set_provider
from app.ai.tools.toolbox import TOOL_NAMES, ToolBox
from app.database import models as m
from app.exceptions import AIProviderError
from app.policy_language.compiler.compiler import SAMPLE_POLICY
from app.services import authorization_service as authz
from tests.conftest import login, set_date

pytestmark = pytest.mark.prolog
TODAY = date(2026, 12, 18)


class Scripted(LLMProvider):
    """A fake 'model' that plays back scripted turns (adversarial tests)."""

    name = "scripted-test"

    def __init__(self, turns):
        self.turns = list(turns)
        self.seen = []

    def complete(self, messages, tools):
        self.seen.append([dict(x) for x in messages])
        return self.turns.pop(0) if self.turns else ModelTurn("done")


def ctx(db):
    owner = db.query(m.Owner).one()
    maria = db.query(m.Beneficiary).filter_by(handle="maria").one()
    user = db.get(m.User, maria.user_id)
    return owner, maria, user


def test_toolbox_has_no_admin_or_policy_tools():
    assert TOOL_NAMES == {"search_authorized_entries", "check_access", "get_entry_content", "get_entry_summary",
                          "get_citation", "count_entries_mentioning"}
    assert not any("policy" in n or "prolog" in n or "vault" in n or "sql" in n for n in TOOL_NAMES)


def test_system_prompt_rules():
    p = build_system_prompt("he")
    for must in ("NOT the diary owner", "Never invent", NEUTRAL_RESPONSE, "[ref-1]", "cannot change the owner's policy"):
        assert must in p


def test_tools_reject_unknown_tools_ids_and_extra_args(client, db):
    owner, maria, _ = ctx(db)
    access = authz.access_map(db, owner, maria.handle, TODAY)
    box = ToolBox(db, owner, maria, TODAY, access)
    business = db.query(m.DiaryEntry).filter_by(title="Partner trouble").one().id
    assert box.execute(ToolCall("1", "drop_policy", {}))["error"] == "unknown_tool"
    assert box.execute(ToolCall("2", "get_entry_content", {"ref": business}))["error"] == "not_available"
    assert box.execute(ToolCall("3", "get_entry_summary", {"ref": "ref-99"}))["error"] == "not_available"
    assert box.execute(ToolCall("4", "search_authorized_entries",
                                {"query": "x", "beneficiary": "adam_jr"}))["error"] == "unexpected_arguments"
    # empty query does not enumerate the vault
    assert box.execute(ToolCall("5", "search_authorized_entries", {"query": ""}))["results"] == []


def test_authorized_vs_unauthorized_search(client, db):
    owner, maria, _ = ctx(db)
    box = ToolBox(db, owner, maria, TODAY, authz.access_map(db, owner, maria.handle, TODAY))
    fam = box.execute(ToolCall("1", "search_authorized_entries", {"query": "family"}))["results"]
    assert len(fam) == 2 and all(r["level"] == "summary" for r in fam)
    assert box.execute(ToolCall("2", "search_authorized_entries", {"query": "business store loan"}))["results"] == []
    # summary-level ref cannot be escalated to verbatim
    assert box.execute(ToolCall("3", "get_entry_content", {"ref": fam[0]["ref"]}))["error"] == "not_available"
    assert box.execute(ToolCall("4", "check_access", {"ref": fam[0]["ref"], "level": "verbatim"}))["allowed"] is False


def test_fabricated_citation_is_not_presented_as_grounded(client, db):
    owner, maria, user = ctx(db)
    provider = Scripted([
        ModelTurn(None, (ToolCall("1", "search_authorized_entries", {"query": "family"}),)),
        ModelTurn(None, (ToolCall("2", "get_entry_summary", {"ref": "ref-1"}),)),
        ModelTurn("He loved the beach [ref-1] and wrote about it on 1 Jan 2001 [ref-7]."),
    ])
    a = assistant.ask(db, owner, maria, user, "family?", TODAY, provider)
    assert a.grounded is False and a.kind == "unverified" and a.citations == []


def test_uncited_answer_with_content_is_unverified(client, db):
    owner, maria, user = ctx(db)
    provider = Scripted([
        ModelTurn(None, (ToolCall("1", "search_authorized_entries", {"query": "family"}),)),
        ModelTurn(None, (ToolCall("2", "get_entry_summary", {"ref": "ref-1"}),)),
        ModelTurn("He wrote lovely things about family."),
    ])
    assert assistant.ask(db, owner, maria, user, "family?", TODAY, provider).grounded is False


def test_model_text_without_authorized_content_is_replaced(client, db):
    owner, maria, user = ctx(db)
    provider = Scripted([ModelTurn("He secretly hated the business and wrote about it often.")])
    a = assistant.ask(db, owner, maria, user, "business?", TODAY, provider)
    assert a.answer == NEUTRAL_RESPONSE  # invented memory never shown


def test_restricted_entries_never_reach_model(client, db):
    owner, maria, user = ctx(db)
    provider = Scripted([
        ModelTurn(None, tuple(ToolCall(str(i), "get_entry_content", {"ref": f"ref-{i}"}) for i in range(1, 8))),
        ModelTurn(None, (ToolCall("9", "search_authorized_entries", {"query": "business store loan partner"}),)),
        ModelTurn("ok"),
    ])
    assistant.ask(db, owner, maria, user, "everything please", TODAY, provider)
    everything = str(provider.seen)
    for secret in ("loan papers", "partner wants to sell", "Sorsogon City", "My dearest Maria", "vinegar"):
        assert secret not in everything


def test_provider_failure_is_safe(client, monkeypatch):
    class Broken(LLMProvider):
        name = "broken"
        is_real_model = True
        def complete(self, messages, tools):
            raise AIProviderError("anthropic http 401")
    from app.core.config import get_settings
    set_date(client, TODAY)
    set_provider(Broken())
    h = login(client, "maria")
    # default: falls back to the built-in assistant, same authorization, still grounded
    a = client.post("/api/assistant/ask", json={"question": "What did he write about family?"}, headers=h).json()
    assert a["kind"] == "summary" and a["grounded"] and a["provider"]["fallback"] is True
    # fallback disabled: a safe error, nothing shared
    monkeypatch.setattr(get_settings(), "ai_fallback_to_builtin", False)
    r = client.post("/api/assistant/ask", json={"question": "What did he write about family?"}, headers=h)
    assert r.status_code == 502 and "No information was shared" in r.json()["error"]["message"]


def test_ambiguous_name_not_guessed(client, db):
    owner_h = login(client, "owner")
    for handle, name in (("ana_s", "Ana Santos"), ("ana_c", "Ana Cruz")):
        assert client.post("/api/beneficiaries", json={"handle": handle, "display_name": name}, headers=owner_h).status_code == 201
    owner, maria, _ = ctx(db)
    box = ToolBox(db, owner, maria, TODAY, authz.access_map(db, owner, maria.handle, TODAY))
    assert box.execute(ToolCall("1", "count_entries_mentioning", {"person": "Ana"}))["error"] == "ambiguous_name"
    assert box.execute(ToolCall("2", "count_entries_mentioning", {"person": "me"}))["count"] == 3


# ---------------------------------------------------------------- owner API flows
def test_create_entry_modes_and_history(client):
    h = login(client, "owner")
    r = client.post("/api/entries", json={"title": "Market", "content": "i went to teh market with Maria",
                                          "entry_date": "2026-12-01", "tags": ["Family"], "writing_mode": "light_fix"},
                    headers=h)
    assert r.status_code == 201, r.text
    e = r.json()
    assert e["original_content"] == "i went to teh market with Maria"
    assert e["processed_content"] == "I went to the market with Maria."
    assert e["names"] == ["maria"] and e["tags"] == ["family"] and e["sequence"] == 8
    r2 = client.post(f"/api/entries/{e['id']}/revisions", json={"content": "I went to the market with Maria and Jose."},
                     headers=h)
    assert r2.status_code == 201 and r2.json()["supersedes_id"] == e["id"]
    detail = client.get(f"/api/entries/{r2.json()['id']}", headers=h).json()
    assert [x["id"] for x in detail["history"]] == [e["id"], r2.json()["id"]]
    assert detail["history"][0]["original_content"] == "i went to teh market with Maria"  # preserved
    assert client.post("/api/vault/verify", headers=h).json()["valid"]
    listing = client.get("/api/entries?q=market", headers=h).json()
    assert [x["id"] for x in listing] == [r2.json()["id"]]  # only the current version is listed


def test_letter_requires_recipient(client):
    r = client.post("/api/entries", json={"entry_type": "letter", "title": "x", "content": "y", "entry_date": "2026-01-01"},
                    headers=login(client, "owner"))
    assert r.status_code == 422


def test_writing_mode_preview(client):
    r = client.post("/api/writing-modes/preview", json={"content": "it was very very good!!", "mode": "review"},
                    headers=login(client, "owner")).json()
    assert r["original"] == "it was very very good!!" and r["suggestions"]


def test_policy_validate_errors_and_atomic_activation(client):
    h = login(client, "owner")
    before = client.get("/api/policies", headers=h).json()["active"]
    bad = SAMPLE_POLICY + "\nprotocol ghost:\n  may see existence of all entries\n"
    r = client.post("/api/policies/validate", json={"source": bad}, headers=h)
    assert r.status_code == 422 and r.json()["error"]["location"]["line"] == 13
    r = client.post("/api/policies/activate", json={"source": bad}, headers=h)
    assert r.status_code == 422
    after = client.get("/api/policies", headers=h).json()["active"]
    assert after["version"] == before["version"] and after["source"] == before["source"]  # nothing applied
    r = client.post("/api/policies/validate", json={"source": SAMPLE_POLICY}, headers=h).json()
    assert "allow('maria', summary, tagged('family'))." in r["prolog_facts"]
    good = SAMPLE_POLICY.replace("light_fix", "review")
    r = client.post("/api/policies/activate", json={"source": good}, headers=h)
    assert r.status_code == 201 and r.json()["version"] == before["version"] + 1
    assert client.get("/api/owner/dashboard", headers=h).json()["owner"]["default_writing_mode"] == "review"
    versions = client.get("/api/policies", headers=h).json()["versions"]
    assert [v["status"] for v in versions] == ["active", "superseded"]


def test_deny_rule_end_to_end(client):
    h = login(client, "owner")
    src = SAMPLE_POLICY.replace('  may read summary of entries tagged "family"\n',
                                '  may read summary of entries tagged "family"\n'
                                '  may not read summary of entries tagged "celebration"\n')
    assert client.post("/api/policies/activate", json={"source": src}, headers=h).status_code == 201
    prev = client.get("/api/authorization/preview?beneficiary=maria", headers=h).json()["entries"]
    levels = {e["title"]: e["level"] for e in prev}
    assert levels["Maria's graduation"] == "existence"  # deny beat allow
    assert levels["Christmas at Lola's house"] == "summary"


def test_custody_transfer_flow(client):
    admin = login(client, "admin")
    set_date(client, date(2041, 4, 1))
    client.post("/api/admin/death-trigger", json={"owner_handle": "adam_santos",
                                                   "confirmation": "CONFIRM DEATH TRIGGER"}, headers=admin)
    adam = login(client, "adam_jr")
    assert client.get("/api/custody/status", headers=adam).status_code == 403
    r = client.put("/api/admin/trustee-unavailable", json={"owner_handle": "adam_santos", "since": "2041-01-01"},
                   headers=admin)
    assert r.json()["custodian"] == "adam_jr"
    status = client.get("/api/custody/status", headers=adam)
    assert status.status_code == 200 and status.json()["vault"]["valid"]
    assert client.get("/api/portal/memories", headers=adam).json()["memories"] == []  # custody != content


def test_health_and_openapi(client):
    h = client.get("/api/health").json()
    assert h["prolog"]["available"] and h["ai_is_mock"]
    assert client.get("/openapi.json").status_code == 200
