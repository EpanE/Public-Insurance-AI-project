"""Retrieval + prompt construction + DeepSeek call."""
from __future__ import annotations

from dataclasses import dataclass, field

from core import embeddings, i18n, llm, vectorstore
from core.config import settings


@dataclass
class Answer:
    text: str
    sources: list[str] = field(default_factory=list)
    tokens: int = 0

    def __str__(self) -> str:
        srcs = "\n".join(f"  - {s}" for s in self.sources)
        return f"{self.text}\n\nSumber:\n{srcs}"


def retrieve(question: str, k: int | None = None, root: str | None = None) -> list[dict]:
    col = vectorstore.get_collection()
    where = {"root": root} if root else None
    return vectorstore.query(col, embeddings.embed_query(question), k or settings.top_k, where)


def build_prompt(question: str, hits: list[dict]) -> str:
    blocks = []
    for i, h in enumerate(hits, 1):
        blocks.append(f"[{i}] {h['meta'].get('heading_path', '?')}\n{h['text']}")
    notes = "\n\n".join(blocks)
    return f"Petikan nota:\n\n{notes}\n\nSoalan: {question}"


def cite(hits: list[dict]) -> list[str]:
    """Distinct source labels, in retrieval order."""
    seen, sources = set(), []
    for h in hits:
        label = h["meta"].get("heading_path", h["meta"].get("source_file", "?"))
        if label not in seen:
            seen.add(label)
            sources.append(label)
    return sources


def answer(
    question: str,
    k: int | None = None,
    root: str | None = None,
    lang: str | None = None,
) -> Answer:
    hits = retrieve(question, k, root)
    if not hits:
        return Answer(i18n.t("no_notes", lang))
    reply = llm.complete(i18n.system_prompt(lang), build_prompt(question, hits))
    return Answer(reply.text, cite(hits), reply.tokens)
