"""Bridge between Python and SWI-Prolog.

Integration method: the ``swipl`` executable is run as a subprocess for every
decision. This was chosen over PySwip because (1) it needs no native binding
that must match the SWI-Prolog build, (2) every query runs in a fresh,
isolated knowledge base so one request's facts can never leak into another
request (FastAPI serves requests on a thread pool, and the embedded PySwip
engine is a single shared global state), and (3) it behaves the same on
Windows, macOS and Linux. Cost: ~40–80 ms per query; queries are batched
(``access_map``) so one question usually needs one or two Prolog calls.

The Python side never decides access. It only:
  * writes facts (compiled policy facts + runtime facts) to a temp file,
  * asks a q_* query from ``prolog/queries/queries.pl``,
  * parses the printed answer.

Any failure — missing executable, timeout, error output, unparsable output —
raises :class:`AuthorizationUnavailable`, which every caller treats as DENY.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from app.domain.protocols.protocol import prolog_quote
from app.exceptions import AuthorizationUnavailable

log = logging.getLogger("alaala.prolog")

PROLOG_DIR = Path(__file__).resolve().parents[2] / "prolog"
RULES_FILE = PROLOG_DIR / "rules" / "access.pl"
QUERIES_FILE = PROLOG_DIR / "queries" / "queries.pl"
LEVELS = ("existence", "summary", "verbatim")
WINDOWS_DEFAULTS = (r"C:\Program Files\swipl\bin\swipl.exe", r"C:\Program Files (x86)\swipl\bin\swipl.exe")
FACTS_HEADER = (":- discontiguous entry/3, entry_title/2, entry_tag/2, entry_mentions/2, "
                "entry_topic/2, integrity_ok/1, protocol/1, allow/3, deny/3, release/3, "
                "beneficiary/1, policy_line/2.\n")


def prolog_date(d: date) -> str:
    return f"date({d.year},{d.month},{d.day})"


@dataclass(frozen=True)
class PrologStatus:
    available: bool
    executable: str | None
    version: str | None
    message: str


class PrologEngine:
    def __init__(self, executable: str | None = None, timeout: float = 10.0):
        self.executable = executable or os.environ.get("ALAALA_SWIPL", "swipl")
        self.timeout = timeout

    # ------------------------------------------------------------ status
    def resolve_executable(self) -> str | None:
        found = shutil.which(self.executable) or (self.executable if Path(self.executable).is_file() else None)
        if found is None and os.name == "nt" and self.executable == "swipl":
            for candidate in WINDOWS_DEFAULTS:  # standard installer locations
                if Path(candidate).is_file():
                    return candidate
        return found

    def status(self) -> PrologStatus:
        exe = self.resolve_executable()
        if not exe:
            return PrologStatus(False, None, None,
                                "SWI-Prolog executable not found. Authorization requests are denied.")
        try:
            out = subprocess.run([exe, "--version"], capture_output=True, text=True,
                                 timeout=self.timeout, stdin=subprocess.DEVNULL)
            ok = self._run_raw("", "q_check") == ["alaala-prolog-ok"]
            return PrologStatus(ok, exe, out.stdout.strip(), "ok" if ok else "rule base failed to load")
        except Exception as exc:  # pragma: no cover - defensive
            return PrologStatus(False, exe, None, f"error: {exc}")

    # ------------------------------------------------------------ core
    def _run_raw(self, facts: str, goal: str) -> list[str]:
        exe = self.resolve_executable()
        if not exe:
            raise AuthorizationUnavailable("swipl not found")
        with tempfile.NamedTemporaryFile("w", suffix=".pl", delete=False, encoding="utf-8") as fh:
            fh.write(":- encoding(utf8).\n" + FACTS_HEADER)
            fh.write(facts)
            facts_path = fh.name
        try:
            files = ",".join(prolog_quote(str(p)) for p in (RULES_FILE, QUERIES_FILE, facts_path))
            cmd = [exe, "-q", "-f", "none", "-g", f"consult([{files}])", "-g", f"run({goal})", "-t", "halt"]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=self.timeout,
                                  stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired as exc:
            raise AuthorizationUnavailable("prolog timeout") from exc
        except OSError as exc:
            raise AuthorizationUnavailable(f"prolog not runnable: {exc}") from exc
        finally:
            try:
                os.unlink(facts_path)
            except OSError:
                pass
        lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
        if proc.returncode != 0 or any(ln.startswith("ERROR") for ln in lines) or \
                ("Warning:" in proc.stderr or "ERROR" in proc.stderr):
            log.error("prolog failure rc=%s stderr=%s", proc.returncode, proc.stderr[:500])
            raise AuthorizationUnavailable("prolog returned an error")
        if lines == ["FAIL"]:
            raise AuthorizationUnavailable("prolog query failed unexpectedly")
        return lines

    # ------------------------------------------------------------ queries
    def access_map(self, facts: str, beneficiary: str, today: date) -> dict[str, str]:
        lines = self._run_raw(facts, f"q_access_map({prolog_quote(beneficiary)}, {prolog_date(today)})")
        if not lines or lines[0] != "BEGIN" or lines[-1] != "END":
            raise AuthorizationUnavailable("malformed access map")
        result: dict[str, str] = {}
        for ln in lines[1:-1]:
            entry_id, _, level = ln.partition("\t")
            if level not in LEVELS:
                raise AuthorizationUnavailable("malformed level")
            result[entry_id] = level
        return result

    def access_matrix(self, facts: str, today: date) -> dict[str, dict[str, str]]:
        """{beneficiary: {entry_id: highest level}} for every registered beneficiary."""
        lines = self._run_raw(facts, f"q_access_matrix({prolog_date(today)})")
        if not lines or lines[0] != "BEGIN" or lines[-1] != "END":
            raise AuthorizationUnavailable("malformed access matrix")
        out: dict[str, dict[str, str]] = {}
        for ln in lines[1:-1]:
            parts = ln.split("\t")
            if len(parts) != 3 or parts[2] not in LEVELS:
                raise AuthorizationUnavailable("malformed matrix row")
            out.setdefault(parts[0], {})[parts[1]] = parts[2]
        return out

    def permitted(self, facts: str, beneficiary: str, entry_id: str, level: str, today: date) -> bool:
        if level not in LEVELS:
            return False
        lines = self._run_raw(facts, f"q_permitted({prolog_quote(beneficiary)}, {prolog_quote(entry_id)}, "
                                     f"{level}, {prolog_date(today)})")
        if lines not in (["allow"], ["deny"]):
            raise AuthorizationUnavailable("malformed decision")
        return lines == ["allow"]

    def explain(self, facts: str, beneficiary: str, entry_id: str, level: str,
                today: date) -> tuple[list[dict], bool]:
        """Proof trace from explain/6: the steps Prolog checked and its decision."""
        if level not in LEVELS:
            raise AuthorizationUnavailable("bad level")
        lines = self._run_raw(facts, f"q_explain({prolog_quote(beneficiary)}, {prolog_quote(entry_id)}, "
                                     f"{level}, {prolog_date(today)})")
        if len(lines) < 3 or lines[0] != "BEGIN" or lines[-1] != "END" or not lines[-2].startswith("DECISION\t"):
            raise AuthorizationUnavailable("malformed explanation")
        decision = lines[-2].split("\t", 1)[1]
        if decision not in ("allow", "deny"):
            raise AuthorizationUnavailable("malformed decision")
        steps = []
        for ln in lines[1:-2]:
            kind, result, line, fact = ln.split("\t", 3)
            steps.append({"step": kind, "ok": result == "ok", "line": int(line), "fact": fact})
        return steps, decision == "allow"

    def checkin(self, facts: str, today: date) -> dict:
        lines = self._run_raw(facts, f"q_checkin({prolog_date(today)})")
        parts = lines[0].split("\t") if len(lines) == 1 else []
        if len(parts) != 3 or parts[0] not in ("ok", "due_soon", "overdue", "never", "not_required"):
            raise AuthorizationUnavailable("malformed check-in status")
        return {"status": parts[0], "days_since": int(parts[1]), "interval": int(parts[2])}

    def custodian(self, facts: str, today: date) -> str:
        lines = self._run_raw(facts, f"q_custodian({prolog_date(today)})")
        if len(lines) != 1:
            raise AuthorizationUnavailable("malformed custodian")
        return lines[0]

    def may_modify_policy(self, facts: str, actor: str) -> bool:
        lines = self._run_raw(facts, f"q_may_modify_policy({prolog_quote(actor)})")
        if lines not in (["yes"], ["no"]):
            raise AuthorizationUnavailable("malformed answer")
        return lines == ["yes"]

    def may_manage_custody(self, facts: str, person: str, operation: str, today: date) -> bool:
        lines = self._run_raw(facts, f"q_may_manage_custody({prolog_quote(person)}, {operation}, "
                                     f"{prolog_date(today)})")
        if lines not in (["yes"], ["no"]):
            raise AuthorizationUnavailable("malformed answer")
        return lines == ["yes"]
