"""UI strings and model system prompts, per language.

Two languages: `ms` (Bahasa Malaysia, the language of the corpus) and `en`.
Retrieval is language-agnostic — the e5 model in `core.embeddings` is
multilingual, so an English question still matches Malay passages. Only the
answer language and the labels change.
"""
from __future__ import annotations

LANGS = ("ms", "en")
DEFAULT = "ms"

STRINGS: dict[str, dict[str, str]] = {
    "ms": {
        "title": "Nota Saya — DeepSeek RAG",
        "app_name": "Nota Saya",
        "subtitle": "DeepSeek RAG · nota kajian anda",
        "send": "Hantar",
        "ask_placeholder": "Tanya soalan tentang nota...",
        "clipboard": "Baca Papan Klip",
        "overlay": "Imbas Skrin",
        "scan": "Imbas",
        "scanning": "Mengimbas...",
        "close": "Tutup",
        "ready": (
            "Sedia. Taip soalan, atau klik 'Imbas Skrin' untuk letak kotak "
            "imbasan di atas soalan pada skrin.\n"
        ),
        "you": "Anda",
        "you_image": "Anda (imej)",
        "answer": "Jawapan",
        "sources": "Sumber",
        "searching": "Mencari nota...",
        "sending_image": "Menghantar imej...",
        "read_on_screen": "Dibaca dari skrin",
        "no_notes": (
            "Tiada nota berkaitan ditemui. Jika anda belum menambah nota, letakkan "
            "fail .md dalam folder notes dan jalankan ingest.py."
        ),
        "error": "ralat",
        "no_clipboard_image": "Tiada imej dalam papan klip. Tekan Win+Shift+S dahulu.",
        "clipboard_not_image": "Papan klip mengandungi fail, bukan imej.",
        "context_reset": "konteks direset",
        "tokens": "token",
        "overlay_hint": "Seret bar untuk gerak · seret sudut untuk saiz · tekan Imbas",
        "empty_capture": "Kotak imbasan terlalu kecil.",
        "no_text": "Tiada teks dikesan dalam kotak imbasan.",
    },
    "en": {
        "title": "My Notes — DeepSeek RAG",
        "app_name": "My Notes",
        "subtitle": "DeepSeek RAG · your study notes",
        "send": "Send",
        "ask_placeholder": "Ask a question about the notes...",
        "clipboard": "Read Clipboard",
        "overlay": "Scan Screen",
        "scan": "Scan",
        "scanning": "Scanning...",
        "close": "Close",
        "ready": (
            "Ready. Type a question, or click 'Scan Screen' to place the scan "
            "box over a question on screen.\n"
        ),
        "you": "You",
        "you_image": "You (image)",
        "answer": "Answer",
        "sources": "Sources",
        "searching": "Searching notes...",
        "sending_image": "Sending image...",
        "read_on_screen": "Read from screen",
        "no_notes": (
            "No relevant notes found. If you have not added any yet, put .md files "
            "in the notes folder and run ingest.py."
        ),
        "error": "error",
        "no_clipboard_image": "No image on the clipboard. Press Win+Shift+S first.",
        "clipboard_not_image": "The clipboard holds files, not an image.",
        "context_reset": "context reset",
        "tokens": "tokens",
        "overlay_hint": "Drag the bar to move · drag the corner to resize · hit Scan",
        "empty_capture": "The scan box is too small.",
        "no_text": "No text detected inside the scan box.",
    },
}

_SYSTEM_MS = (
    "Anda pembantu kajian yang membantu pengguna mengulang kaji nota mereka. "
    "Jawab HANYA berdasarkan petikan nota yang diberi. Jika nota tidak "
    "mengandungi jawapannya, katakan terus terang bahawa nota tidak "
    "menyebutnya — jangan reka jawapan. Jawab dalam Bahasa Malaysia, ringkas "
    "dan tepat."
)

_SYSTEM_EN = (
    "You are a study assistant helping the user revise their own notes. "
    "Answer ONLY from the note excerpts provided. If the notes do "
    "not contain the answer, say so plainly — never invent one. Answer in "
    "English. If the notes are in another language, keep the original technical "
    "term in brackets the first time you use each one. Be concise and precise."
)

# Vision pass: transcription only, no reasoning — keeps output tokens tiny.
_TRANSCRIBE_MS = (
    "Salin semula SEMUA teks dalam imej ini dengan tepat, termasuk soalan dan "
    "setiap pilihan jawapan (A, B, C, D). Jangan jawab soalan itu. Jangan "
    "tambah komen. Jika tiada teks, balas: TIADA TEKS."
)
_TRANSCRIBE_EN = (
    "Transcribe ALL text in this image exactly, including the question and "
    "every answer option (A, B, C, D). Do not answer the question. Do not add "
    "commentary. If there is no text, reply: NO TEXT."
)


def _lang(lang: str | None) -> str:
    return lang if lang in LANGS else DEFAULT


def t(key: str, lang: str | None = None) -> str:
    """UI string. Falls back to the Malay string, then to the key itself, so a
    missing translation shows something readable instead of raising."""
    code = _lang(lang)
    return STRINGS[code].get(key) or STRINGS[DEFAULT].get(key) or key


def system_prompt(lang: str | None = None) -> str:
    return _SYSTEM_EN if _lang(lang) == "en" else _SYSTEM_MS


def transcribe_prompt(lang: str | None = None) -> str:
    return _TRANSCRIBE_EN if _lang(lang) == "en" else _TRANSCRIBE_MS
