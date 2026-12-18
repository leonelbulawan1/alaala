"""Component 6 — AI tools: the ONLY way the model touches diary data.

A ``ToolBox`` is bound to one question from one beneficiary. It is created
*after* Prolog has produced that beneficiary's access map, and it only ever
loads rows whose ids are in that map. The model:

* never sees internal entry ids — it gets opaque per-question references
  (``ref-1``, ``ref-2``...), so it cannot guess or fabricate ids;
* cannot pass a beneficiary id, an owner id, SQL, or a Prolog goal;
* has no tool that changes policy, runs Prolog administration, or lists
  the vault.

Every content-bearing tool re-checks the specific level with Prolog right
before returning content (defence in depth).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Callable

from sqlalchemy.orm import Session

from app.ai.providers.base import ToolCall
from app.database import models as m
from app.domain.models.people import Beneficiary as DomainBeneficiary, resolve_person
from app.exceptions import AccessDenied, AlaalaError, AmbiguousName
from app.functional import pipeline as fp
from app.services import authorization_service as authz
from app.services.vault_service import row_to_entry

RANK = {"existence": 1, "summary": 2, "verbatim": 3}
STOPWORDS = frozenset("""a an the and or but of to in on at for with from by about as is was were be been being
did do does done ever he she they him her his hers their them it its me my i you your we our us what when
where who whom why how which that this these those there here show tell give write wrote written say said
think thought feel felt any some all anything something everything have has had can could would should will
please know want like just really much many more most so not no yes letter letters entry entries diary""".split())

def stem(word: str) -> str:
    """Tiny deterministic stemmer: enough to match 'kids'/'kid', 'graduated'/'graduation'."""
    for suffix, repl in (("ations", "at"), ("ation", "at"), ("ings", ""), ("ing", ""), ("ied", "y"),
                         ("ies", "y"), ("ed", ""), ("es", ""), ("s", "")):
        if suffix == "es" and word.endswith("es") and not word[:-2].endswith(("s", "x", "z", "ch", "sh")):
            continue
        if word.endswith(suffix) and len(word) - len(suffix) >= 3 and not word.endswith("ss"):
            return word[: -len(suffix)] + repl
    return word


def query_terms(query: str) -> set[str]:
    """Keywords from a question, plus topic names implied by synonyms (e.g. kids -> family)."""
    words = [w for w in re.findall(r"[a-z]+", query.lower()[:300]) if w not in STOPWORDS and len(w) > 2]
    terms = {stem(w) for w in words} | set(words)
    for topic, keys in fp.TOPIC_LEXICON.items():
        if any(w in keys or w == topic for w in words):
            terms.add(topic)
    return terms


TOOL_SCHEMAS: list[dict] = [
    {"name": "search_authorized_entries",
     "description": "Search diary entries that this person is allowed to read (summary or full text). "
                    "Use short keywords (people, places, events, topics). Returns opaque references, dates and "
                    "the permitted level. Search again with different keywords if nothing is found.",
     "parameters": {"type": "object", "properties": {
         "query": {"type": "string", "maxLength": 300},
         "kind": {"type": "string", "enum": ["any", "text", "letter"]},
         "year": {"type": "integer", "minimum": 1900, "maximum": 2200,
                  "description": "Only entries written in this year"}},
         "required": ["query"], "additionalProperties": False}},
    {"name": "check_access",
     "description": "Ask the Prolog policy engine whether a level is permitted for a reference.",
     "parameters": {"type": "object", "properties": {
         "ref": {"type": "string"}, "level": {"type": "string", "enum": ["existence", "summary", "verbatim"]}},
         "required": ["ref", "level"], "additionalProperties": False}},
    {"name": "get_entry_content",
     "description": "Return the original, verbatim text of an entry. Only works with verbatim permission.",
     "parameters": {"type": "object", "properties": {"ref": {"type": "string"}},
                    "required": ["ref"], "additionalProperties": False}},
    {"name": "get_entry_summary",
     "description": "Return a permitted summary of an entry (never the verbatim text).",
     "parameters": {"type": "object", "properties": {"ref": {"type": "string"}},
                    "required": ["ref"], "additionalProperties": False}},
    {"name": "get_citation",
     "description": "Return citation information (date, title, type) for a reference.",
     "parameters": {"type": "object", "properties": {"ref": {"type": "string"}},
                    "required": ["ref"], "additionalProperties": False}},
    {"name": "count_entries_mentioning",
     "description": "Count entries mentioning a person that the asker may know exist. Use person='me' "
                    "for the asker. Returns only a number.",
     "parameters": {"type": "object", "properties": {"person": {"type": "string", "maxLength": 60}},
                    "required": ["person"], "additionalProperties": False}},
]
TOOL_NAMES = frozenset(t["name"] for t in TOOL_SCHEMAS)


@dataclass
class RefInfo:
    ref: str
    entry_id: str
    level: str
    entry_type: str
    date: str
    title: str


@dataclass
class ToolBox:
    db: Session
    owner: m.Owner
    beneficiary: m.Beneficiary
    today: date
    access: dict[str, str]                     # entry_id -> level, from Prolog
    facts: str | None = None                   # one Prolog fact snapshot for this question
    summarizer: Callable[[str, str], str] | None = None  # optional model summariser (text, pronoun)
    refs: dict[str, RefInfo] = field(default_factory=dict)
    supplied: dict[str, str] = field(default_factory=dict)   # ref -> "summary" | "verbatim" | "citation"
    existence_count: int | None = None
    log: list[dict] = field(default_factory=list)

    # ------------------------------------------------------------ plumbing
    def schemas(self) -> list[dict]:
        return TOOL_SCHEMAS

    def execute(self, call: ToolCall) -> dict:
        handlers: dict[str, Callable[..., dict]] = {
            "search_authorized_entries": self.search_authorized_entries,
            "check_access": self.check_access,
            "get_entry_content": self.get_entry_content,
            "get_entry_summary": self.get_entry_summary,
            "get_citation": self.get_citation,
            "count_entries_mentioning": self.count_entries_mentioning,
        }
        if call.name not in handlers:
            result = {"error": "unknown_tool"}
        elif not isinstance(call.arguments, dict) or "__invalid__" in call.arguments:
            result = {"error": "invalid_arguments"}
        else:
            allowed = set(next(t for t in TOOL_SCHEMAS if t["name"] == call.name)["parameters"]["properties"])
            if set(call.arguments) - allowed:
                result = {"error": "unexpected_arguments"}
            else:
                try:
                    result = handlers[call.name](**call.arguments)
                except TypeError:
                    result = {"error": "invalid_arguments"}
                except AccessDenied:
                    result = {"error": "not_available"}
        self.log.append({"tool": call.name, "ok": "error" not in result})
        return result

    def _rows(self, min_level: str) -> list[m.DiaryEntry]:
        ids = [eid for eid, lvl in self.access.items() if RANK[lvl] >= RANK[min_level]]
        if not ids:
            return []
        return self.db.query(m.DiaryEntry).filter(m.DiaryEntry.id.in_(ids),
                                                  m.DiaryEntry.owner_id == self.owner.id).all()

    def _ref_for(self, row: m.DiaryEntry) -> RefInfo:
        for info in self.refs.values():
            if info.entry_id == row.id:
                return info
        ref = f"ref-{len(self.refs) + 1}"
        info = RefInfo(ref, row.id, self.access[row.id], row.entry_type, row.entry_date.isoformat(), row.title)
        self.refs[ref] = info
        return info

    def _lookup(self, ref: str) -> RefInfo:
        info = self.refs.get(str(ref))
        if info is None:
            raise AccessDenied("unknown reference")
        return info

    # ------------------------------------------------------------ tools
    def search_authorized_entries(self, query: str, kind: str = "any", year: int | None = None) -> dict:
        terms = query_terms(query)
        rows = self._rows("summary")
        if kind in ("text", "letter"):
            rows = [r for r in rows if r.entry_type == kind]
        if year is not None:
            rows = [r for r in rows if r.entry_date.year == int(year)]
        scored = []
        for r in rows:
            meta = {t.tag for t in r.tags} | {t.topic for t in r.topics} | {n.name for n in r.names} | \
                {stem(w) for w in re.findall(r"[a-z]+", r.title.lower())}
            body = {stem(w) for w in re.findall(r"[a-z]+", r.processed_content.lower())}
            score = sum(3 for w in terms if w in meta) + sum(1 for w in terms if w in body)
            if terms and score == 0:
                continue
            if not terms and kind == "any" and year is None:
                continue  # an empty query does not list the vault
            scored.append((score, r))
        scored.sort(key=lambda sr: (-sr[0], sr[1].entry_date))
        results = []
        for _, r in scored[:8]:
            info = self._ref_for(r)
            results.append({"ref": info.ref, "date": info.date, "level": info.level, "entry_type": info.entry_type})
        return {"results": results}

    def check_access(self, ref: str, level: str) -> dict:
        info = self._lookup(ref)
        try:
            authz.require(self.db, self.owner, self.beneficiary.handle, info.entry_id, level, self.today,
                          facts=self.facts)
            return {"ref": info.ref, "level": level, "allowed": True}
        except AccessDenied:
            return {"ref": info.ref, "level": level, "allowed": False}

    def get_entry_content(self, ref: str) -> dict:
        info = self._lookup(ref)
        authz.require(self.db, self.owner, self.beneficiary.handle, info.entry_id, "verbatim", self.today,
                      facts=self.facts)
        row = self.db.get(m.DiaryEntry, info.entry_id)
        rendered = row_to_entry(row).render("verbatim", pronoun=self.owner.pronoun)
        self.supplied[info.ref] = "verbatim"
        return {"ref": info.ref, "date": info.date, "title": info.title, "entry_type": info.entry_type,
                "content": rendered["content"]}

    def get_entry_summary(self, ref: str) -> dict:
        info = self._lookup(ref)
        authz.require(self.db, self.owner, self.beneficiary.handle, info.entry_id, "summary", self.today,
                      facts=self.facts)
        row = self.db.get(m.DiaryEntry, info.entry_id)
        entry = row_to_entry(row)
        summary = entry.summary(pronoun=self.owner.pronoun)
        if self.summarizer is not None:
            summary = self.summarizer(entry.processed_content, self.owner.pronoun) or summary
        self.supplied.setdefault(info.ref, "summary")
        return {"ref": info.ref, "date": info.date, "title": info.title, "summary": summary}

    def get_citation(self, ref: str) -> dict:
        info = self._lookup(ref)
        self.supplied.setdefault(info.ref, "citation")
        return {"ref": info.ref, "date": info.date, "title": info.title, "entry_type": info.entry_type}

    def count_entries_mentioning(self, person: str) -> dict:
        key = (person or "").strip().lower()
        if key in ("me", "i", "myself", self.beneficiary.handle):
            handle = self.beneficiary.handle
        else:
            people = [DomainBeneficiary(b.handle, b.display_name)
                      for b in self.db.query(m.Beneficiary).filter_by(owner_id=self.owner.id).all()]
            try:
                handle = resolve_person(key, people).handle
            except AmbiguousName:
                return {"error": "ambiguous_name"}
            except AlaalaError:
                return {"count": 0}
        ids = list(self.access)
        if not ids:
            self.existence_count = 0
            return {"count": 0}
        names = {handle, *(b.display_name.split()[0].lower() for b in
                           self.db.query(m.Beneficiary).filter_by(owner_id=self.owner.id, handle=handle).all())}
        n = (self.db.query(m.EntryName.entry_id).filter(m.EntryName.entry_id.in_(ids),
                                                         m.EntryName.name.in_(names)).distinct().count())
        self.existence_count = n
        return {"count": n}
