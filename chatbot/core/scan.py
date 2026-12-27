"""Screen-scan pipeline: image -> transcription -> grounded answer.

Two API calls per scan, on purpose:

1. the vision model transcribes the text inside the box and nothing else —
   short output, so the expensive image call stays cheap;
2. that transcription goes through the ordinary retrieval path in `core.rag`,
   so a scanned question is answered from the notes and cites chapters exactly
   like a typed one.

Nothing accumulates between scans. Each scan is a fresh pair of stateless
calls, and `ScanSession.reset()` drops the image and transcription once the
answer has been shown, so scan #10 costs the same as scan #1.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from PIL import Image

from core import i18n, llm, perf, rag

_NO_TEXT_MARKERS = ("tiada teks", "no text")


@dataclass
class ScanResult:
    extracted: str
    text: str
    sources: list[str] = field(default_factory=list)
    tokens: int = 0


def _looks_empty(text: str) -> bool:
    stripped = text.strip().strip(".!").lower()
    return not stripped or stripped in _NO_TEXT_MARKERS


def scan(image: Image.Image, lang: str | None = None) -> ScanResult:
    vision = llm.ask_about_image(image, i18n.transcribe_prompt(lang))
    extracted = vision.text.strip()
    if _looks_empty(extracted):
        perf.note(outcome="no_text")
        return ScanResult("", i18n.t("no_text", lang), [], vision.tokens)
    answer = rag.answer(extracted, lang=lang)
    return ScanResult(extracted, answer.text, answer.sources, vision.tokens + answer.tokens)


class ScanSession:
    """Holds at most one scan result, and only until it has been rendered.

    This is the whole of the app's "memory". Keeping it to one slot — and
    clearing that slot right after display — is what stops repeated scanning
    from growing the prompt, and with it the bill.
    """

    def __init__(self) -> None:
        self.last: ScanResult | None = None

    def run(self, image: Image.Image, lang: str | None = None) -> ScanResult:
        self.last = scan(image, lang)
        return self.last

    def reset(self) -> None:
        self.last = None
