"""Component 3 — writing mode tests (OOP / polymorphism)."""

import pytest

from app.exceptions import ValidationFailed
from app.writing_modes.modes import (LightFix, Review, Verbatim, WritingMode, describe_modes,
                                     get_writing_mode)

TEXT = "i went to teh market today.it was very very busy!! i beleive prices went up"


def test_abstract_base():
    with pytest.raises(TypeError):
        WritingMode()  # type: ignore[abstract]


def test_verbatim_preserves_exactly():
    r = Verbatim().apply(TEXT)
    assert r.processed == TEXT and not r.changed and r.original == TEXT


def test_light_fix():
    r = LightFix().apply(TEXT)
    assert r.processed == "I went to the market today. It was very busy!! I believe prices went up."
    assert "teh" not in r.processed and "beleive" not in r.processed
    assert r.original == TEXT
    assert any(op.kind == "replace" for op in r.diff)


def test_review_has_suggestions_and_distinct_version():
    r = Review().apply(TEXT)
    assert r.original == TEXT and r.processed != TEXT
    assert "very very" not in r.processed and "!!" not in r.processed
    kinds = " ".join(s.suggestion for s in r.suggestions)
    assert "intensifier" in kinds and "punctuation" in kinds
    assert all(s.explanation for s in r.suggestions)


def test_polymorphic_selection():
    modes: list[WritingMode] = [get_writing_mode(c) for c in ("verbatim", "light_fix", "review")]
    assert [type(m) for m in modes] == [Verbatim, LightFix, Review]
    outputs = {m.code: m.apply(TEXT).processed for m in modes}
    assert outputs["verbatim"] == TEXT and outputs["light_fix"] != TEXT
    with pytest.raises(ValidationFailed):
        get_writing_mode("rewrite_everything")
    assert [d["code"] for d in describe_modes()] == ["verbatim", "light_fix", "review"]


def test_original_unchanged_after_all_modes():
    original = str(TEXT)
    for code in ("verbatim", "light_fix", "review"):
        get_writing_mode(code).apply(original)
    assert original == TEXT
