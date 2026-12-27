"""Organic palette + bundled fonts, shared by chat_app.py and overlay.py.

Colors extracted from the "Nota Insurans" Claude Design mockup. Fonts are
registered privately for this process only (Windows `AddFontResourceExW`
with `FR_PRIVATE`) so nothing is installed system-wide and nothing is left
behind when the app exits. If registration fails for any reason (not
Windows, files missing), FONT_DISPLAY/FONT_BODY fall back to a system font
so the app still runs.
"""
from __future__ import annotations

import ctypes
import sys
from pathlib import Path

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"

# ---- palette ----
BG = "#F5EAD8"            # page / root window background
CARD = "#EBDDC5"          # chat window card background
BUBBLE_ANSWER = "#F9F4ED"  # assistant bubble / answer card background
BUBBLE_USER = "#FFF2EB"    # user bubble background
BAR_DARK = "#2E2B25"       # dark bars (scan bar, answer-panel title bar)
TEXT = "#201E1D"           # primary text
ACCENT = "#C67139"         # primary orange (buttons, scan pill)
ACCENT_DARK = "#8C491A"    # section labels (SUMBER, JAWAPAN, ...)
PILL_INACTIVE = "#474238"  # inactive pill/badge background
BORDER = "#A19786"         # outline / border
MUTED = "#6B6357"          # muted / secondary text

_FONT_DISPLAY_NAME = "Caprasimo"
_FONT_BODY_NAME = "Figtree"
_fonts_ready = False


def load_fonts() -> bool:
    """Registers the bundled fonts for this process. Safe to call more than
    once. Returns whether both families are usable."""
    global _fonts_ready
    if _fonts_ready:
        return True
    if sys.platform != "win32":
        return False

    FR_PRIVATE = 0x10
    files = [ASSETS_DIR / "Caprasimo-Regular.ttf", ASSETS_DIR / "Figtree-Variable.ttf"]
    ok = True
    for f in files:
        if not f.exists():
            ok = False
            continue
        added = ctypes.windll.gdi32.AddFontResourceExW(str(f), FR_PRIVATE, 0)
        ok = ok and bool(added)
    _fonts_ready = ok
    return ok


def FONT_DISPLAY(size: int, weight: str = "normal") -> tuple:
    name = _FONT_DISPLAY_NAME if _fonts_ready else "Segoe UI"
    return (name, size, weight)


def FONT_BODY(size: int, weight: str = "normal") -> tuple:
    name = _FONT_BODY_NAME if _fonts_ready else "Segoe UI"
    return (name, size, weight)
