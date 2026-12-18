"""Component 1 — object-oriented diary model tests."""

from datetime import date

import pytest

from app.domain.entries.entry import Entry, LetterEntry, TextEntry, build_entry
from app.domain.models.people import Beneficiary, Owner, Trustee, resolve_person
from app.domain.protocols.protocol import (Grant, MentioningSelector, Protocol, ReleaseGrant,
                                           TaggedSelector)
from app.domain.vault.vault import Vault
from app.exceptions import AmbiguousName, AppendOnlyViolation, PolicyFrozen, TamperDetected, ValidationFailed


def make_text(**kw):
    base = dict(owner_id="o1", title="A day", content="Today I went home.", entry_date=date(2020, 1, 1),
                tags=["family"])
    base.update(kw)
    return TextEntry(**base)


def test_entry_is_abstract():
    with pytest.raises(TypeError):
        Entry(owner_id="o1", title="t", content="c", entry_date=date(2020, 1, 1))  # type: ignore[abstract]


def test_inheritance():
    assert issubclass(TextEntry, Entry) and issubclass(LetterEntry, Entry)
    letter = LetterEntry(owner_id="o1", title="To my daughter", content="Dear Maria...",
                         entry_date=date(2021, 5, 1), recipient="maria")
    assert isinstance(letter, Entry)
    assert letter.recipient == "maria"


def test_encapsulation_blocks_mutation():
    e = make_text()
    with pytest.raises(AppendOnlyViolation):
        e.original_content = "changed"  # sealed: no attribute can be reassigned
    assert e.original_content == "Today I went home."
    with pytest.raises(AppendOnlyViolation):
        e.foo = 1
    with pytest.raises(AppendOnlyViolation):
        del e.title


def test_validation():
    with pytest.raises(ValidationFailed):
        make_text(title="  ")
    with pytest.raises(ValidationFailed):
        make_text(content="")
    with pytest.raises(ValidationFailed):
        make_text(tags=["Bad!Tag"])
    with pytest.raises(ValidationFailed):
        LetterEntry(owner_id="o1", title="t", content="c", entry_date=date(2020, 1, 1), recipient="")


def test_polymorphic_render_and_type():
    text = make_text()
    letter = LetterEntry(owner_id="o1", title="To my daughter", content="My dear Maria, I love you.",
                         entry_date=date(2021, 5, 1), recipient="maria")
    entries: list[Entry] = [text, letter]
    assert [e.prolog_type for e in entries] == ["text", "letter"]
    assert text.render("existence") == {"level": "existence"}
    assert "content" not in text.render("summary")
    assert letter.render("verbatim")["kind"] == "letter"
    assert letter.render("verbatim")["content"] == "My dear Maria, I love you."
    assert letter.summary().startswith("A personal letter.")
    assert text.describe() != letter.describe()


def test_repr_does_not_leak_content():
    e = make_text(content="secret business plans")
    assert "secret" not in repr(e)


def test_build_entry_factory():
    assert isinstance(build_entry("text", owner_id="o", title="t", content="c", entry_date=date.today()), TextEntry)
    with pytest.raises(ValidationFailed):
        build_entry("video", owner_id="o", title="t", content="c", entry_date=date.today())


def test_owner_death_freezes_policy():
    owner = Owner("o1", "Adam Santos")
    owner.set_default_writing_mode("review")
    owner.trigger_death()
    assert owner.is_deceased
    with pytest.raises(PolicyFrozen):
        owner.set_default_writing_mode("verbatim")


def test_beneficiary_and_resolution():
    maria = Beneficiary("maria", "Maria Santos")
    maria2 = Beneficiary("maria_c", "Maria Cruz")
    adam = Beneficiary("adam_jr", "Adam Santos Jr.")
    assert resolve_person("adam_jr", [maria, adam]) is adam
    assert resolve_person("Maria", [maria, adam]) is maria
    with pytest.raises(AmbiguousName):
        resolve_person("maria", [maria2, Beneficiary("maria_s", "Maria Santos")])
    with pytest.raises(ValidationFailed):
        Beneficiary("Bad Handle", "x")
    t = Trustee("atty_reyes", "Atty. Reyes")
    t.mark_unavailable(date(2040, 1, 1))
    assert t.unavailable_since == date(2040, 1, 1)


def test_protocol_and_grants_to_prolog():
    p = Protocol("maria")
    p.add(Grant("maria", "existence", MentioningSelector("maria")))
    p.add(Grant("maria", "summary", TaggedSelector("family")))
    p.add(Grant("maria", "summary", TaggedSelector("family")))  # duplicate ignored
    assert len(p.grants) == 2
    assert p.to_prolog()[1] == "allow('maria', existence, mentioning('maria'))."
    assert ReleaseGrant("To my daughter", "maria", date(2040, 5, 1)).to_prolog() == \
        "release('To my daughter', 'maria', date(2040,5,1))."
    with pytest.raises(ValidationFailed):
        p.add(Grant("adam_jr", "summary", TaggedSelector("x")))


def test_vault_append_only_and_chain():
    v = Vault("o1")
    a = v.append(make_text(title="one"))
    b = v.append(make_text(title="two"))
    assert a.sequence == 1 and b.previous_hash == a.entry_hash
    assert v.verify().valid
    with pytest.raises(AppendOnlyViolation):
        v.update(a)
    with pytest.raises(AppendOnlyViolation):
        v.delete(a)
    with pytest.raises(AppendOnlyViolation):
        v.append(a)  # already sealed
    rev = v.append(a.revise(content="Today I went home early."))
    assert rev.supersedes_id == a.id
    assert [e.id for e in v.current_entries()] == [b.id, rev.id]
    assert [e.id for e in v.history(rev.id)] == [a.id, rev.id]
    assert v.get(a.id).original_content == "Today I went home."  # original preserved
    with pytest.raises(AppendOnlyViolation):
        v.append(a.revise(content="again"))  # a is no longer the latest version
    records = v.records()
    records[0]["original_content"] = "tampered"
    from app.functional.hashing import assert_chain_valid
    with pytest.raises(TamperDetected):
        assert_chain_valid(records)
