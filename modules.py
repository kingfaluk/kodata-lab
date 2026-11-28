"""
modules.py
==========
Tracks which optional department is enabled for this installation —
currently just Dentistry (Laboratory is always on, it's the core product).
Stored as a single row in saas_system_meta so the choice survives restarts.

Defaults to enabled so installs that were already using Dentistry before
this toggle existed don't lose access the first time this code runs.
"""
import json
import sys
from pathlib import Path

from database.db import connect

_KEY = "module_dentistry_enabled"


def is_dentistry_enabled() -> bool:
    root = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).parent
    try:
        product = json.loads((root / "config.json").read_text(encoding="utf-8")).get("product", "lab")
        if product == "dentistry":
            return True
        if product == "lab":
            return False
    except (OSError, ValueError):
        pass
    conn = connect()
    try:
        row = conn.execute(
            "SELECT value FROM saas_system_meta WHERE key = ?", (_KEY,)
        ).fetchone()
        return row is None or row[0] == "1"
    finally:
        conn.close()


def set_dentistry_enabled(enabled: bool) -> None:
    conn = connect()
    try:
        conn.execute("""
            INSERT INTO saas_system_meta (key, value) VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
        """, (_KEY, "1" if enabled else "0"))
        conn.commit()
    finally:
        conn.close()
