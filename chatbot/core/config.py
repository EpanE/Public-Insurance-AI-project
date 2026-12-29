"""Loads settings from .env. Import `settings` and read attributes."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")


def _parse_roots(raw: str) -> dict[str, Path]:
    """CORPUS_ROOTS is "label=path;label=path". Relative paths resolve against
    the project root so the .env stays portable."""
    roots: dict[str, Path] = {}
    for entry in raw.split(";"):
        entry = entry.strip()
        if not entry:
            continue
        if "=" not in entry:
            raise ValueError(
                f"CORPUS_ROOTS entry {entry!r} must be in 'label=path' form"
            )
        label, path = entry.split("=", 1)
        p = Path(path.strip())
        if not p.is_absolute():
            p = PROJECT_ROOT / p
        roots[label.strip()] = p
    if not roots:
        raise ValueError("CORPUS_ROOTS is empty")
    return roots


@dataclass(frozen=True)
class Settings:
    api_key: str = os.getenv("DEEPSEEK_API_KEY", "")
    base_url: str = "https://api.deepseek.com"
    llm_model: str = os.getenv("LLM_MODEL", "deepseek-v4-flash")
    vision_model: str = os.getenv("VISION_MODEL", "deepseek-v4-flash-vision-exp")
    embed_model: str = os.getenv("EMBED_MODEL", "intfloat/multilingual-e5-small")
    chroma_path: Path = PROJECT_ROOT / os.getenv("CHROMA_PATH", "data/chroma_db")
    collection: str = "notes"
    corpus_roots: dict[str, Path] = field(
        default_factory=lambda: _parse_roots(os.getenv("CORPUS_ROOTS", "notes=notes"))
    )
    # File names to leave out of the index, "a.md;b.md": contents pages, answer keys.
    skip_files: frozenset[str] = frozenset(
        name.strip() for name in os.getenv("SKIP_FILES", "").split(";") if name.strip()
    )
    top_k: int = int(os.getenv("TOP_K", "6"))
    default_lang: str = os.getenv("DEFAULT_LANG", "ms")
    # Longest edge an uploaded screenshot is downscaled to. Image tokens
    # dominate the cost of a scan and typed exam text reads fine at this size.
    max_image_edge: int = int(os.getenv("MAX_IMAGE_EDGE", "1600"))
    # Timings per request in logs/<date>/. PERF_LOG=0 turns it off.
    perf_log: bool = os.getenv("PERF_LOG", "1").strip().lower() not in ("0", "false", "no", "off")
    max_chunk_chars: int = 1200
    chunk_overlap_chars: int = 150

    def require_api_key(self) -> str:
        if not self.api_key:
            raise RuntimeError(
                "DEEPSEEK_API_KEY missing. Copy .env.example to .env and fill it in."
            )
        return self.api_key


settings = Settings()
