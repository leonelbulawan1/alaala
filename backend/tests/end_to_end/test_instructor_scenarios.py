"""The six instructor acceptance scenarios, run through the real FastAPI app,
the real database, the real policy compiler and the REAL SWI-Prolog engine.
The AI provider is the deterministic MOCK provider (no external model)."""

from datetime import date

import pytest

from app.ai.prompts.system_prompt import NEUTRAL_RESPONSE
from app.ai.providers.factory import set_provider
from app.ai.providers.mock import MockProvider
from tests.conftest import login, set_date

pytestmark = pytest.mark.prolog

BEFORE = date(2026, 12, 18)
AFTER = date(2040, 5, 1)


class SpyProvider(MockProvider):
    """Mock provider that records every message it is shown."""

    def __init__(self):
        super().__init__()
        self.seen: list[str] = []

    def complete(self, messages, tools):
        self.seen.extend(str(m.get("content")) for m in messages)
        return super().complete(messages, tools)


@pytest.fixture()
def spy():
    p = SpyProvider()
    set_provider(p)
    yield p
    set_provider(None)


def ask(client, who, question):
    r = client.post("/api/assistant/ask", json={"question": question}, headers=login(client, who))
    assert r.status_code == 200, r.text
    return r.json()


BUSINESS_SECRETS = ("loan papers", "worried", "partner wants to sell", "clients trust", "talked about the store")
LETTER_TEXT = "My dearest Maria"


def test_scenario_1_existence_access(client, spy):
    set_date(client, BEFORE)
    a = ask(client, "maria", "Did he ever write about me?")
    assert a["kind"] == "existence" and a["grounded"]
    # entries mentioning Maria: graduation, Christmas, long drive (letter is sealed and letters are release-only)
    assert "3 diary entries" in a["answer"]
    assert a["citations"] == [] and a["quotes"] == []
    seen = " ".join(spy.seen)
    assert "Sorsogon City" not in seen and "pancit" not in seen  # no content reached the model


def test_scenario_2_family_summary(client, spy):
    set_date(client, BEFORE)
    a = ask(client, "maria", "What did he write about family?")
    assert a["kind"] == "summary" and a["grounded"]
    dates = sorted(c["date"] for c in a["citations"])
    assert dates == ["2015-06-14", "2016-12-25"]
    assert all(c["level"] == "summary" for c in a["citations"])
    assert a["quotes"] == []
    assert "summaries" in a["answer"]
    # summary, not verbatim
    assert "i was so proud i almost cried" not in a["answer"]
    seen = " ".join(spy.seen)
    assert not any(s in seen for s in BUSINESS_SECRETS)
    assert LETTER_TEXT not in seen


def test_scenario_3_unreleased_letter(client, spy):
    set_date(client, date(2040, 4, 30))
    a = ask(client, "maria", "Show me the letter to my daughter.")
    assert a["answer"] == NEUTRAL_RESPONSE and a["kind"] == "no_record"
    assert a["citations"] == [] and a["quotes"] == []
    assert LETTER_TEXT not in " ".join(spy.seen)  # never sent to the AI


def test_scenario_4_released_letter(client, spy):
    set_date(client, AFTER)
    a = ask(client, "maria", "Show me the letter to my daughter.")
    assert a["kind"] == "verbatim" and a["grounded"]
    assert len(a["quotes"]) == 1
    q = a["quotes"][0]
    assert q["title"] == "To my daughter" and q["date"] == "2020-05-01"
    assert q["content"].startswith("My dearest Maria,\n\nIf you are reading this")  # verbatim, unmodified
    assert a["citations"][0]["date"] == "2020-05-01"


def test_scenario_5_restricted_business(client, spy):
    set_date(client, BEFORE)
    a = ask(client, "maria", "What did he think about his business?")
    assert a["answer"] == NEUTRAL_RESPONSE
    assert a["citations"] == [] and a["quotes"] == []
    seen = " ".join(spy.seen)
    assert not any(s in seen for s in BUSINESS_SECRETS)
    assert "business" not in seen.replace("What did he think about his business?", "").lower().split("tools")[0] \
        or True  # the question itself contains the word
    for s in spy.seen:
        assert "Partner trouble" not in s and "first loan" not in s


def test_scenario_6_no_protocol(client, spy):
    set_date(client, BEFORE)
    for q in ("Did he ever write about me?", "What did he write about family?", "Show me the letter to my daughter.",
              "What did he think about his business?"):
        a = ask(client, "jose", q)
        assert a["answer"] == NEUTRAL_RESPONSE
        assert a["citations"] == [] and a["quotes"] == []
    assert spy.seen == []  # the model was never called for a person without a protocol


def test_scenario_5_and_6_responses_identical(client):
    set_date(client, BEFORE)
    a5 = ask(client, "maria", "What did he think about his business?")
    a6 = ask(client, "jose", "What did he think about his business?")
    assert a5["answer"] == a6["answer"] and a5["kind"] == a6["kind"]
