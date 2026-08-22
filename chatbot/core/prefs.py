"""Tiny JSON preference store at data/prefs.json.

Only holds things the user toggles in the UI (currently the language). Config
that belongs to the deployment stays in .env / core.config.
"""
from __future__ import annotations

import json
from typing import Any

from core.config import PROJECT_ROOT, settings

PREFS_PATH = PROJECT_ROOT / "data" / "prefs.json"

_DEFAULTS: dict[str, Any] = {"lang": settings.default_lang}


def load() -> dict[str, Any]:
    """Never raises — a corrupt or missing file just means defaults."""
    prefs = dict(_DEFAULTS)
    try:
        prefs.update(json.loads(PREFS_PATH.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    return prefs


def get(key: str) -> Any:
    return load().get(key, _DEFAULTS.get(key))


def save(**kwargs: Any) -> dict[str, Any]:
    prefs = load()
    prefs.update(kwargs)
    PREFS_PATH.parent.mkdir(parents=True, exist_ok=True)
    PREFS_PATH.write_text(json.dumps(prefs, indent=2), encoding="utf-8")
    return prefs
