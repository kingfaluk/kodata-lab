"""SQLite online backups for Lab and Dentistry installations."""
import json
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

from database.db import DB_NAME


def _base():
    return Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).parent


def _settings_path():
    return _base() / "backup_settings.json"


def load_settings():
    settings = {"enabled": True, "frequency": "daily", "destination": "", "last_backup": ""}
    try:
        settings.update(json.loads(_settings_path().read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):
        pass
    return settings


def save_settings(settings):
    _settings_path().write_text(json.dumps(settings, indent=2), encoding="utf-8")


def create_backup(destination=None):
    folder = Path(destination) if destination else _base() / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"kodata_lab_{datetime.now():%Y%m%d_%H%M%S}.db"
    source, output = sqlite3.connect(DB_NAME), sqlite3.connect(str(target))
    try:
        source.backup(output)
    finally:
        output.close()
        source.close()
    settings = load_settings()
    settings["last_backup"] = datetime.now().isoformat(timespec="seconds")
    save_settings(settings)
    return target


def backup_if_due():
    settings = load_settings()
    if not settings["enabled"]:
        return None
    days = {"daily": 1, "weekly": 7, "monthly": 30}.get(settings["frequency"], 1)
    try:
        last = datetime.fromisoformat(settings["last_backup"])
    except (ValueError, TypeError):
        last = datetime.min
    if datetime.now() >= last + timedelta(days=days):
        return create_backup(settings["destination"] or None)
    return None
