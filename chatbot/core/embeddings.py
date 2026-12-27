"""Local embeddings via sentence-transformers.

The corpus is Bahasa Malaysia, so the model must be multilingual —
`all-MiniLM-L6-v2` is English-only and retrieves poorly here. The e5 family
also requires `query: ` / `passage: ` prefixes; omitting them degrades results
silently, so the prefixing lives in here rather than at each call site.
"""
from __future__ import annotations

from functools import lru_cache

from sentence_transformers import SentenceTransformer

from core import perf
from core.config import settings


@lru_cache(maxsize=1)
def _model() -> SentenceTransformer:
    return SentenceTransformer(settings.embed_model)


def _needs_prefix() -> bool:
    return "e5" in settings.embed_model.lower()


def embed_passages(texts: list[str]) -> list[list[float]]:
    payload = [f"passage: {t}" for t in texts] if _needs_prefix() else texts
    return _model().encode(
        payload, normalize_embeddings=True, show_progress_bar=len(payload) > 256
    ).tolist()


def embed_query(text: str) -> list[float]:
    payload = f"query: {text}" if _needs_prefix() else text
    if _model.cache_info().currsize == 0:
        with perf.stage("model_load"):
            _model()
        perf.note(cold=True)
    with perf.stage("embed"):
        return _model().encode(payload, normalize_embeddings=True).tolist()
