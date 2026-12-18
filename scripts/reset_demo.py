#!/usr/bin/env python3
"""Delete the local SQLite database and re-create the fictional demo data.

    python scripts/reset_demo.py
"""
import os
import subprocess
import sys
from pathlib import Path

backend = Path(__file__).resolve().parents[1] / "backend"
db = backend / "alaala.db"
if db.exists():
    db.unlink()
    print("Removed", db)
sys.exit(subprocess.call([sys.executable, "-m", "app.seed"], cwd=backend, env={**os.environ}))
