"""Component 2 — Entry processing (functional programming).

Every function in this module is *pure*:

* it depends only on its arguments (plus module-level constants that are
  immutable ``frozenset``/``tuple``/``MappingProxyType`` values),
* it never mutates its arguments,
* it performs no I/O and reads no clock or random source,
* the same input always yields the same output.

Data flows through immutable, frozen dataclasses whose collections are
tuples. The pipeline is a composition of independent stages::

    original -> normalize -> extract -> correct -> diff -> ProcessedEntry
"""

from __future__ import annotations

import difflib
import re
import unicodedata
from dataclasses import dataclass, field, replace
from functools import reduce
from types import MappingProxyType
from typing import Callable, Iterable, Mapping

# --------------------------------------------------------------------------
# Immutable data
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class DiffOp:
    """One word-level edit between two texts."""

    kind: str  # "equal" | "insert" | "delete" | "replace"
    before: str
    after: str


@dataclass(frozen=True, slots=True)
class Extraction:
    names: tuple[str, ...] = ()
    topics: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ProcessedEntry:
    """The result of running the pipeline. ``original`` is carried through
    untouched so callers can always prove the original was preserved."""

    original: str
    normalized: str
    corrected: str
    extraction: Extraction = field(default_factory=Extraction)
    diff: tuple[DiffOp, ...] = ()

    @property
    def changed(self) -> bool:
        return any(op.kind != "equal" for op in self.diff)


# --------------------------------------------------------------------------
# Configuration (immutable constants)
# --------------------------------------------------------------------------

TOPIC_LEXICON: Mapping[str, frozenset[str]] = MappingProxyType({
    "family": frozenset({"family", "daughter", "son", "wife", "husband", "mother", "father",
                         "mom", "dad", "children", "kids", "child", "grandchild", "sister",
                         "brother", "home", "lola", "lolo", "parents"}),
    "business": frozenset({"business", "company", "client", "clients", "store", "shop",
                           "profit", "loan", "investors", "sales", "partner", "contract",
                           "employees", "revenue"}),
    "health": frozenset({"health", "doctor", "hospital", "sick", "illness", "medicine",
                         "check-up", "checkup", "clinic"}),
    "faith": frozenset({"church", "prayer", "pray", "faith", "mass", "god"}),
    "travel": frozenset({"trip", "travel", "beach", "flight", "journey", "visited", "manila"}),
    "work": frozenset({"work", "office", "job", "boss", "colleague", "meeting"}),
    "celebration": frozenset({"birthday", "wedding", "graduation", "christmas", "fiesta",
                              "anniversary", "celebrated"}),
    "friendship": frozenset({"friend", "friends", "barkada", "classmate"}),
})

# Words that are capitalised for grammatical rather than "this is a name" reasons.
NON_NAME_WORDS: frozenset[str] = frozenset({
    "i", "the", "a", "an", "and", "but", "or", "so", "today", "yesterday", "tomorrow",
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
    "january", "february", "march", "april", "may", "june", "july", "august", "september",
    "october", "november", "december", "we", "she", "he", "they", "it", "my", "our", "his",
    "her", "this", "that", "there", "when", "what", "dear", "love", "christmas", "god",
    "mass", "lord", "if", "in", "on", "at", "after", "before", "then", "also", "with",
    "to", "for", "of", "you", "your", "manila", "sorsogon", "bulan", "philippines",
})

# Deterministic correction dictionary (common misspellings -> correction).
SPELLING_FIXES: Mapping[str, str] = MappingProxyType({
    "teh": "the", "recieve": "receive", "recieved": "received", "beleive": "believe",
    "becuase": "because", "becasue": "because", "freind": "friend", "freinds": "friends",
    "untill": "until", "wich": "which", "alot": "a lot", "definately": "definitely",
    "seperate": "separate", "occured": "occurred", "tommorow": "tomorrow",
    "tomorow": "tomorrow", "goverment": "government", "wierd": "weird", "thier": "their",
    "dont": "don't", "cant": "can't", "wont": "won't", "didnt": "didn't", "im": "I'm",
    "ive": "I've", "isnt": "isn't", "wasnt": "wasn't", "doesnt": "doesn't",
    "familly": "family", "buisness": "business", "bussiness": "business",
    "daugther": "daughter", "happyness": "happiness", "realy": "really",
})

_WORD_RE = re.compile(r"[A-Za-z][A-Za-z'\-]*")


# --------------------------------------------------------------------------
# Stage 1 — normalize
# --------------------------------------------------------------------------


def normalize(text: str) -> str:
    """Canonicalise encoding and whitespace without changing wording.

    * Unicode NFC, unify line endings, convert tabs/NBSP to spaces
    * collapse runs of spaces, strip trailing spaces on each line
    * collapse 3+ blank lines to one blank line, strip outer whitespace
    """
    t = unicodedata.normalize("NFC", text)
    t = t.replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ").replace("\u00a0", " ")
    t = "\n".join(re.sub(r" {2,}", " ", line).rstrip() for line in t.split("\n"))
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


# --------------------------------------------------------------------------
# Stage 2 — extract names and topics
# --------------------------------------------------------------------------


def _sentence_starts(text: str) -> frozenset[int]:
    """Indices where a sentence begins (capitalisation there is not evidence of a name)."""
    starts = {0}
    for m in re.finditer(r"[.!?]\s+|\n+", text):
        starts.add(m.end())
    return frozenset(starts)


def extract_names(text: str, known_names: Iterable[str] = ()) -> tuple[str, ...]:
    """Extract person names that literally appear in ``text``.

    Two deterministic sources, nothing is invented:
    1. ``known_names`` (the owner's registered people) that occur as whole words;
    2. capitalised words that are not at a sentence start and not common words.

    Names are returned lower-cased, de-duplicated and sorted.
    """
    lowered = text.lower()
    found = {n.lower() for n in known_names
             if n and re.search(rf"\b{re.escape(n.lower())}\b", lowered)}
    starts = _sentence_starts(text)
    for m in _WORD_RE.finditer(text):
        word = m.group(0)
        if (word[0].isupper() and m.start() not in starts
                and word.lower() not in NON_NAME_WORDS and len(word) > 1):
            found.add(re.sub(r"'s$", "", word.lower()).strip("'-"))
    return tuple(sorted(found))


def extract_topics(text: str, lexicon: Mapping[str, frozenset[str]] = TOPIC_LEXICON) -> tuple[str, ...]:
    words = frozenset(re.sub(r"'s$", "", w.lower()) for w in _WORD_RE.findall(text))
    return tuple(sorted(topic for topic, keys in lexicon.items() if words & keys))


def extract(text: str, known_names: Iterable[str] = ()) -> Extraction:
    return Extraction(names=extract_names(text, known_names), topics=extract_topics(text))


# --------------------------------------------------------------------------
# Stage 3 — correct (light-fix rules). Each rule is a pure str -> str.
# --------------------------------------------------------------------------


def _match_case(original: str, replacement: str) -> str:
    if original.isupper() and len(original) > 1:
        return replacement.upper()
    if original[0].isupper():
        return replacement[0].upper() + replacement[1:]
    return replacement


def fix_spelling(text: str, fixes: Mapping[str, str] = SPELLING_FIXES) -> str:
    return re.sub(
        r"\b[A-Za-z]+\b",
        lambda m: _match_case(m.group(0), fixes[m.group(0).lower()])
        if m.group(0).lower() in fixes else m.group(0),
        text,
    )


def fix_pronoun_i(text: str) -> str:
    return re.sub(r"\bi\b(?=(\s|'|$|[.,!?]))", "I", text)


def fix_spacing_around_punctuation(text: str) -> str:
    t = re.sub(r" +([,.;:!?])", r"\1", text)          # no space before punctuation
    t = re.sub(r"([,;:])(?=[A-Za-z])", r"\1 ", t)       # space after , ; :
    t = re.sub(r"(?<=[a-z]{2})([.!?])(?=[A-Za-z]{2})", r"\1 ", t)  # space after sentence end
    return t


def fix_repeated_words(text: str) -> str:
    return re.sub(r"\b(\w+)(\s+\1\b)+", r"\1", text, flags=re.IGNORECASE)


def fix_sentence_capitalisation(text: str) -> str:
    def cap(m: re.Match) -> str:
        return m.group(1) + m.group(2).upper()
    t = re.sub(r"(^|[.!?]\s+|\n)([a-z])", cap, text)
    return t


def fix_terminal_punctuation(text: str) -> str:
    lines = text.split("\n")
    return "\n".join(
        line + "." if line and line[-1].isalnum() and len(line.split()) > 3 else line
        for line in lines
    )


LIGHT_FIX_RULES: tuple[Callable[[str], str], ...] = (
    fix_spelling,
    fix_repeated_words,
    fix_pronoun_i,
    fix_spacing_around_punctuation,
    fix_sentence_capitalisation,
    fix_terminal_punctuation,
)


def compose(*functions: Callable[[str], str]) -> Callable[[str], str]:
    """Left-to-right function composition."""
    return lambda value: reduce(lambda acc, f: f(acc), functions, value)


def correct(text: str, rules: tuple[Callable[[str], str], ...] = LIGHT_FIX_RULES) -> str:
    return compose(*rules)(text)


# --------------------------------------------------------------------------
# Stage 4 — diff
# --------------------------------------------------------------------------


def diff(before: str, after: str) -> tuple[DiffOp, ...]:
    """Word-level diff. Whitespace tokens are kept so the diff round-trips."""
    a = re.findall(r"\S+|\s+", before)
    b = re.findall(r"\S+|\s+", after)
    matcher = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    return tuple(
        DiffOp(kind=tag, before="".join(a[i1:i2]), after="".join(b[j1:j2]))
        for tag, i1, i2, j1, j2 in matcher.get_opcodes()
    )


def diff_summary(ops: tuple[DiffOp, ...]) -> Mapping[str, int]:
    counts = {"insert": 0, "delete": 0, "replace": 0}
    for op in ops:
        if op.kind in counts:
            counts[op.kind] += 1
    return MappingProxyType(counts)


def apply_diff(ops: tuple[DiffOp, ...]) -> tuple[str, str]:
    """Reconstruct (before, after) from a diff – used to prove the diff is lossless."""
    return "".join(op.before for op in ops), "".join(op.after for op in ops)


# --------------------------------------------------------------------------
# Whole pipeline
# --------------------------------------------------------------------------


def process(
    original: str,
    *,
    known_names: Iterable[str] = (),
    corrector: Callable[[str], str] = correct,
) -> ProcessedEntry:
    """Run the full pipeline. ``corrector`` is injected so writing modes can
    choose identity (verbatim) or light-fix without this function changing."""
    known = tuple(known_names)
    normalized = normalize(original)
    extraction = extract(normalized, known)
    corrected = corrector(normalized)
    return ProcessedEntry(
        original=original,
        normalized=normalized,
        corrected=corrected,
        extraction=extraction,
        diff=diff(original, corrected),
    )


def with_tags(extraction: Extraction, tags: Iterable[str]) -> Extraction:
    """Example of an immutable update: returns a *new* Extraction."""
    return replace(extraction, topics=tuple(sorted(set(extraction.topics) | {t.lower() for t in tags})))


def identity(text: str) -> str:
    return text


PRONOUNS: Mapping[str, Mapping[str, str]] = MappingProxyType({
    "he": MappingProxyType({"i": "he", "me": "him", "my": "his", "mine": "his", "myself": "himself",
                            "i'm": "he was", "i've": "he had", "i'll": "he would", "i'd": "he would",
                            "am": "was"}),
    "she": MappingProxyType({"i": "she", "me": "her", "my": "her", "mine": "hers", "myself": "herself",
                             "i'm": "she was", "i've": "she had", "i'll": "she would", "i'd": "she would",
                             "am": "was"}),
    "they": MappingProxyType({"i": "they", "me": "them", "my": "their", "mine": "theirs",
                              "myself": "themselves", "i'm": "they were", "i've": "they had",
                              "i'll": "they would", "i'd": "they would", "am": "were"}),
})


LOWERABLE: frozenset[str] = frozenset({"he", "she", "they", "we", "the", "it", "this", "that", "there",
                                       "our", "his", "her", "their", "a", "an", "after", "before", "when"})


def to_third_person(sentence: str, pronoun: str = "he") -> str:
    table = PRONOUNS.get(pronoun, PRONOUNS["they"])
    return re.sub(
        r"\b[A-Za-z']+\b",
        lambda m: table.get(m.group(0).lower(), m.group(0)),
        sentence,
    )


def summarize(text: str, *, pronoun: str = "he", topics: Iterable[str] = (),
              max_words: int = 28) -> str:
    """Deterministic *reported* summary used for summary-level permission.

    It never returns the entry verbatim: it reports the topics, then the gist
    of the first sentence rewritten in the third person and truncated. Real
    LLM providers may produce better summaries, but they only ever receive
    text that already passed authorization.
    """
    protected = re.sub(r"\b(Jr|Sr|Mr|Mrs|Ms|Dr|Atty|St|Sto|Sta)\.", lambda m: m.group(1) + "\u2024", normalize(text))
    sentences = [s.replace("\u2024", ".") for s in re.split(r"(?<=[.!?])\s+", protected) if s]
    first = sentences[0] if sentences else ""
    verb = "wrote that"
    if len(first.split()) < 6 and len(sentences) > 1:  # a heading-like fragment
        fragment = first.rstrip(".!?")
        first = f"{fragment[0].lower() + fragment[1:] if fragment.split()[0].lower() in LOWERABLE else fragment}: {sentences[1]}"
        verb = "wrote about"
    first = re.sub(r"^(today|yesterday|tonight|this morning|this afternoon|this evening),?\s+", "", first,
                   flags=re.IGNORECASE)
    gist = to_third_person(first, pronoun).rstrip(".!?")
    words = gist.split()
    if len(words) > max_words:
        gist = " ".join(words[:max_words]) + "…"
    topic_list = tuple(topics)
    lead = f"An entry touching on {', '.join(topic_list)}" if topic_list else "An entry"
    subject = pronoun.capitalize() if pronoun in PRONOUNS else "They"
    head = gist.split(" ", 1)[0].lower() if gist else ""
    gist_clause = (gist[0].lower() + gist[1:]) if gist and head in LOWERABLE else gist
    return f"{lead}. {subject} {verb} {gist_clause}." if gist else f"{lead}."
