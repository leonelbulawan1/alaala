#!/usr/bin/env python3
"""Alaala environment verification (Windows, macOS, Linux).

    python scripts/check_environment.py

Checks Python, Node.js, npm, SWI-Prolog (and that it can run the actual
access rules), and the backend Python packages. Exit code 0 = ready.
"""

from __future__ import annotations

import importlib
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
OK, WARN, FAIL = "OK  ", "WARN", "FAIL"
problems = 0


def report(status: str, what: str, detail: str = "") -> None:
    global problems
    if status == FAIL:
        problems += 1
    print(f"[{status}] {what}{(' — ' + detail) if detail else ''}")


def run(cmd: list[str]) -> str | None:
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL,
                             shell=(os.name == "nt" and cmd[0] in ("npm", "npx")))
        return (out.stdout or out.stderr).strip()
    except (OSError, subprocess.TimeoutExpired):
        return None


print(f"Alaala environment check on {platform.system()} {platform.release()} ({platform.machine()})\n")

# Python
v = sys.version_info
report(OK if v >= (3, 11) else FAIL, f"Python {v.major}.{v.minor}.{v.micro}", "" if v >= (3, 11) else "Python 3.11+ required")

# Node / npm
node = run(["node", "--version"])
if node and node.startswith("v") and int(node[1:].split(".")[0]) >= 20:
    report(OK, f"Node.js {node}")
else:
    report(FAIL, "Node.js", f"found {node!r}; Node 20+ required (https://nodejs.org)")
npm = run(["npm", "--version"])
report(OK if npm else FAIL, f"npm {npm or ''}".strip(), "" if npm else "npm not found")

# SWI-Prolog
swipl = os.environ.get("ALAALA_SWIPL", "swipl")
exe = shutil.which(swipl) or (swipl if Path(swipl).is_file() else None)
if not exe and os.name == "nt":
    for candidate in (r"C:\Program Files\swipl\bin\swipl.exe", r"C:\Program Files (x86)\swipl\bin\swipl.exe"):
        if Path(candidate).is_file():
            exe = candidate
            report(WARN, "swipl is not on PATH", f"found {candidate}; set ALAALA_SWIPL to this path or add it to PATH")
            break
if not exe:
    report(FAIL, "SWI-Prolog", "not found. Install it — see README 'SWI-Prolog setup'. "
                               "Without it Alaala denies every access request (fail closed).")
else:
    ver = run([exe, "--version"])
    report(OK, f"SWI-Prolog: {ver}")
    tests = BACKEND / "prolog" / "tests" / "access_tests.pl"
    out = subprocess.run([exe, "-q", "-g", f"consult('{tests.as_posix()}'), run_tests", "-t", "halt"],
                         capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
    report(OK if out.returncode == 0 else FAIL, "Prolog access-rule self test (plunit)",
           "" if out.returncode == 0 else out.stderr[-400:])

# Backend packages
sys.path.insert(0, str(BACKEND))
for mod in ("fastapi", "uvicorn", "pydantic", "pydantic_settings", "sqlalchemy", "alembic", "bcrypt", "jwt", "httpx", "pytest"):
    try:
        m = importlib.import_module(mod)
        report(OK, f"python package {mod} {getattr(m, '__version__', '')}".strip())
    except ImportError:
        report(FAIL, f"python package {mod}", "run: pip install -r backend/requirements.txt")

# Frontend deps
report(OK if (ROOT / "frontend" / "node_modules").is_dir() else WARN, "frontend/node_modules",
       "" if (ROOT / "frontend" / "node_modules").is_dir() else "run: cd frontend && npm install")

# .env
env_ok = (ROOT / ".env").is_file() or (BACKEND / ".env").is_file()
report(OK if env_ok else WARN, ".env file", "" if env_ok else "copy .env.example to .env and set ALAALA_SECRET_KEY")

print("\nReady." if problems == 0 else f"\n{problems} problem(s) found.")
sys.exit(0 if problems == 0 else 1)
