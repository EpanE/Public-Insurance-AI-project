"""ChromaDB wrapper. Embeddings are supplied by core.embeddings, so the
collection is created with no embedding function of its own."""
from __future__ import annotations

from typing import Any

import chromadb

from core.config import settings


def client() -> chromadb.ClientAPI:
    settings.chroma_path.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(path=str(settings.chroma_path))


def get_collection(reset: bool = False):
    c = client()
    if reset:
        try:
            c.delete_collection(settings.collection)
        except Exception:
            pass  # first run: nothing to delete
    return c.get_or_create_collection(
        settings.collection, metadata={"hnsw:space": "cosine"}
    )


def add(collection, ids, documents, embeddings, metadatas, batch_size: int = 256):
    for i in range(0, len(ids), batch_size):
        sl = slice(i, i + batch_size)
        collection.upsert(
            ids=ids[sl],
            documents=documents[sl],
            embeddings=embeddings[sl],
            metadatas=metadatas[sl],
        )


def query(collection, embedding, k: int, where: dict | None = None) -> list[dict[str, Any]]:
    res = collection.query(
        query_embeddings=[embedding],
        n_results=k,
        where=where,
        include=["documents", "metadatas", "distances"],
    )
    return [
        {"text": doc, "meta": meta, "distance": dist}
        for doc, meta, dist in zip(
            res["documents"][0], res["metadatas"][0], res["distances"][0]
        )
    ]
