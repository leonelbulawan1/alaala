"""Component 2 — functional pipeline and hash chain tests."""

import dataclasses
from types import MappingProxyType

import pytest

from app.exceptions import TamperDetected
from app.functional import pipeline as fp
from app.functional.hashing import (GENESIS_HASH, assert_chain_valid, chain, compute_hash,
                                    verify_chain)

RAW = "  today i went to teh beach with Maria  and Jose.\r\n\r\n\r\nit was realy fun fun "


def test_normalize():
    assert fp.normalize(RAW) == "today i went to teh beach with Maria and Jose.\n\nit was realy fun fun"
    assert fp.normalize(fp.normalize(RAW)) == fp.normalize(RAW)  # idempotent


def test_extract_names_and_topics():
    names = fp.extract_names("Today I visited Lola with Maria. Jose was there.", known_names=["lola"])
    assert names == ("jose", "lola", "maria") or names == ("lola", "maria")  # "Jose" starts a sentence
    assert "today" not in names and "i" not in names
    assert fp.extract_names("We met maria at church.", known_names=["maria"]) == ("maria",)
    assert fp.extract_topics("My daughter's birthday and the store's profit") == ("business", "celebration", "family")
    assert fp.extract_topics("Nothing relevant here") == ()


def test_extract_does_not_invent():
    assert fp.extract("the rain fell.", known_names=["maria"]) == fp.Extraction((), ())


def test_correct():
    out = fp.correct(fp.normalize(RAW))
    assert out == "Today I went to the beach with Maria and Jose.\n\nIt was really fun."
    assert fp.fix_spacing_around_punctuation("hi , there.Next") == "hi, there. Next"
    assert fp.fix_spelling("Teh END") == "The END"


def test_diff_lossless_and_meaningful():
    ops = fp.diff("I went to teh store", "I went to the store")
    assert any(op.kind == "replace" and op.before == "teh" and op.after == "the" for op in ops)
    assert fp.apply_diff(ops) == ("I went to teh store", "I went to the store")
    assert fp.diff_summary(ops)["replace"] == 1
    assert all(op.kind == "equal" for op in fp.diff("same", "same"))


def test_immutability():
    result = fp.process(RAW, known_names=["maria"])
    assert result.original == RAW  # original preserved byte for byte
    with pytest.raises(dataclasses.FrozenInstanceError):
        result.corrected = "x"  # type: ignore[misc]
    assert isinstance(result.diff, tuple) and isinstance(result.extraction.names, tuple)
    assert isinstance(fp.TOPIC_LEXICON, MappingProxyType)
    ext = fp.Extraction(("maria",), ("family",))
    ext2 = fp.with_tags(ext, ["Work"])
    assert ext.topics == ("family",) and ext2.topics == ("family", "work")


def test_deterministic():
    assert fp.process(RAW, known_names=["maria"]) == fp.process(RAW, known_names=["maria"])


def test_identity_corrector_keeps_text():
    r = fp.process("teh  end", corrector=fp.identity)
    assert r.corrected == "teh end"  # only normalized
    assert r.original == "teh  end"


def test_summary_is_not_verbatim():
    text = "I took Maria to the fiesta in Bulan and we laughed all day. Then we went home."
    s = fp.summarize(text, pronoun="he", topics=("celebration", "family"))
    assert s.startswith("An entry touching on celebration, family. He wrote that he took Maria")
    assert text not in s


# ------------------------------------------------------------------ hash chain

def _records():
    return chain([
        {"entry_id": "a", "owner_id": "o", "entry_type": "text", "title": "t1", "entry_date": "2020-01-01",
         "original_content": "one", "processed_content": "one", "writing_mode": "verbatim",
         "tags": ["b", "a"], "supersedes_id": None, "created_at": "2020-01-01T00:00:00"},
        {"entry_id": "b", "owner_id": "o", "entry_type": "text", "title": "t2", "entry_date": "2020-01-02",
         "original_content": "two", "processed_content": "two", "writing_mode": "verbatim",
         "tags": [], "supersedes_id": None, "created_at": "2020-01-02T00:00:00"},
        {"entry_id": "c", "owner_id": "o", "entry_type": "letter", "title": "t3", "entry_date": "2020-01-03",
         "original_content": "three", "processed_content": "three", "writing_mode": "verbatim",
         "tags": [], "supersedes_id": None, "created_at": "2020-01-03T00:00:00"},
    ])


def test_initial_and_subsequent_hash():
    recs = _records()
    assert recs[0]["previous_hash"] == GENESIS_HASH
    assert recs[1]["previous_hash"] == recs[0]["entry_hash"]
    assert len(recs[0]["entry_hash"]) == 64
    assert compute_hash({**recs[0], "tags": ["a", "b"]}) == recs[0]["entry_hash"]  # canonical tag order


def test_valid_chain():
    report = assert_chain_valid(_records())
    assert report.valid and report.to_dict()["verified_count"] == 3


def test_modified_record_detected():
    recs = [dict(r) for r in _records()]
    recs[1]["original_content"] = "TWO"
    report = verify_chain(recs)
    assert not report.valid and report.tampered == ("b",)
    assert report.trusted_ids == frozenset({"a"})
    with pytest.raises(TamperDetected):
        assert_chain_valid(recs)


def test_broken_chain_detected():
    recs = [dict(r) for r in _records()]
    del recs[1]  # remove a record
    report = verify_chain(recs)
    assert report.broken_links == ("c",)


def test_head_mismatch_detected():
    recs = _records()
    assert not verify_chain(recs[:2], expected_head=recs[2]["entry_hash"]).valid  # truncated tail
