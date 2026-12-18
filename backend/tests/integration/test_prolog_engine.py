"""Component 4 — access rules executed by the REAL SWI-Prolog (no mocks)."""

import shutil
import subprocess
from datetime import date
from pathlib import Path

import pytest

from app.authorization.facts import EntryMeta, KnowledgeBase
from app.authorization.prolog_engine import PrologEngine
from app.exceptions import AuthorizationUnavailable
from app.policy_language.compiler.compiler import SAMPLE_POLICY, compile_policy

pytestmark = pytest.mark.prolog
requires_swipl = pytest.mark.skipif(shutil.which("swipl") is None, reason="SWI-Prolog not installed")
BACKEND = Path(__file__).resolve().parents[2]
TODAY = date(2026, 12, 18)

POLICY = SAMPLE_POLICY + """
protocol jose:
  may read verbatim of entries tagged "recipes"
  may read summary of entries tagged "family"
  may not read summary of entries tagged "private"
"""


def kb(*, deceased=False, frozen=False, trusted=None, unavailable_since=None, policy=POLICY):
    entries = (
        EntryMeta("e_fiesta", "text", date(2019, 6, 1), "Fiesta", ("family",), ("maria",), ("family",)),
        EntryMeta("e_mention", "text", date(2020, 2, 2), "Market", (), ("maria",), ()),
        EntryMeta("e_business", "text", date(2021, 3, 3), "Store", ("business",), (), ("business",)),
        EntryMeta("e_private", "text", date(2021, 4, 4), "Family secret", ("family", "private"), (), ()),
        EntryMeta("e_recipe", "text", date(2018, 1, 1), "Adobo", ("recipes",), (), ()),
        EntryMeta("e_letter", "letter", date(2022, 1, 1), "To my daughter", (), ("maria",), ()),
    )
    ids = frozenset(e.id for e in entries) if trusted is None else frozenset(trusted)
    cp = compile_policy(policy, ["maria", "adam_jr", "jose", "pedro"])
    return KnowledgeBase("owner_adam", deceased, frozen, ("maria", "adam_jr", "jose", "pedro"), entries, ids,
                         "atty_reyes", unavailable_since, cp.facts).all_facts()


@pytest.fixture(scope="module")
def engine():
    return PrologEngine()


@requires_swipl
def test_native_plunit_suite_passes():
    proc = subprocess.run(["swipl", "-q", "-g", "consult('prolog/tests/access_tests.pl'), run_tests", "-t", "halt"],
                          cwd=BACKEND, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
    assert proc.returncode == 0, proc.stderr


@requires_swipl
def test_registered_beneficiary_with_protocol(engine):
    assert engine.access_map(kb(), "maria", TODAY) == {"e_fiesta": "summary", "e_mention": "existence",
                                                    "e_private": "summary"}  # deny on private is jose-only


@requires_swipl
def test_missing_protocol_denied_by_default(engine):
    assert engine.access_map(kb(), "pedro", TODAY) == {}       # registered, no protocol
    assert engine.access_map(kb(), "someone_else", TODAY) == {}  # not registered


@requires_swipl
def test_permission_levels(engine):
    f = kb()
    assert engine.permitted(f, "maria", "e_mention", "existence", TODAY)
    assert not engine.permitted(f, "maria", "e_mention", "summary", TODAY)
    assert engine.permitted(f, "maria", "e_fiesta", "summary", TODAY)
    assert not engine.permitted(f, "maria", "e_fiesta", "verbatim", TODAY)
    assert engine.permitted(f, "jose", "e_recipe", "verbatim", TODAY)
    assert not engine.permitted(f, "maria", "e_business", "existence", TODAY)


@requires_swipl
def test_deny_overrides_allow(engine):
    f = kb()
    assert not engine.permitted(f, "jose", "e_private", "summary", TODAY)
    assert engine.permitted(f, "jose", "e_private", "existence", TODAY)  # lower level not denied
    assert engine.permitted(f, "jose", "e_fiesta", "summary", TODAY)


@requires_swipl
def test_release_dates(engine):
    f = kb()
    assert not engine.permitted(f, "maria", "e_letter", "verbatim", date(2040, 4, 30))
    assert not engine.permitted(f, "maria", "e_letter", "existence", date(2040, 4, 30))
    assert engine.permitted(f, "maria", "e_letter", "verbatim", date(2040, 5, 1))
    assert not engine.permitted(f, "jose", "e_letter", "verbatim", date(2041, 1, 1))


@requires_swipl
def test_tampered_entry_not_released(engine):
    f = kb(trusted={"e_mention"})
    assert engine.access_map(f, "maria", TODAY) == {"e_mention": "existence"}


@requires_swipl
def test_policy_freeze(engine):
    assert engine.may_modify_policy(kb(), "owner_adam")
    assert not engine.may_modify_policy(kb(), "maria")
    assert not engine.may_modify_policy(kb(deceased=True), "owner_adam")
    assert not engine.may_modify_policy(kb(frozen=True), "owner_adam")
    # access decisions continue under the frozen policy
    assert engine.access_map(kb(deceased=True, frozen=True), "maria", TODAY)["e_fiesta"] == "summary"


@requires_swipl
def test_trustee_unavailability_and_custody(engine):
    assert engine.custodian(kb(), date(2041, 6, 1)) == "atty_reyes"
    since = date(2041, 1, 1)
    assert engine.custodian(kb(unavailable_since=since), date(2041, 3, 31)) == "atty_reyes"  # 89 days
    assert engine.custodian(kb(unavailable_since=since), date(2041, 4, 1)) == "adam_jr"      # 90 days
    f = kb(unavailable_since=since, deceased=True)
    assert engine.may_manage_custody(f, "adam_jr", "verify_integrity", date(2041, 4, 1))
    assert not engine.may_manage_custody(f, "atty_reyes", "verify_integrity", date(2041, 4, 1))
    assert engine.access_map(f, "adam_jr", date(2041, 4, 1)) == {}  # custody != content


def test_missing_prolog_fails_closed():
    broken = PrologEngine(executable="/nonexistent/swipl")
    assert not broken.status().available
    with pytest.raises(AuthorizationUnavailable):
        broken.access_map(kb(), "maria", TODAY)
    with pytest.raises(AuthorizationUnavailable):
        broken.permitted(kb(), "maria", "e_fiesta", "summary", TODAY)


@requires_swipl
def test_broken_facts_fail_closed(engine):
    with pytest.raises(AuthorizationUnavailable):
        engine.access_map("this is not prolog(.", "maria", TODAY)
