"""Per-computer Lab/Dentistry interface preferences."""
import json
import sys
from pathlib import Path

_ROOT = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).parent.parent
_PATH = _ROOT / "data" / "ui_prefs.json"
_DEFAULT = {"theme": "light", "language": "en"}


def _read():
    try:
        return {**_DEFAULT, **json.loads(_PATH.read_text(encoding="utf-8"))}
    except (OSError, ValueError, TypeError):
        return dict(_DEFAULT)


def get_language():
    return _read().get("language", "en")


def set_language(language):
    _PATH.parent.mkdir(parents=True, exist_ok=True)
    data = _read()
    data["language"] = language
    _PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def get_theme():
    return _read().get("theme", "light")


def set_theme(value):
    _PATH.parent.mkdir(parents=True, exist_ok=True)
    data = _read()
    data["theme"] = "dark" if value == "dark" else "light"
    _PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
