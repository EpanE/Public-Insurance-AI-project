"""Rebuild the vector index from every root in CORPUS_ROOTS.

Full rebuild each run. That is fine for a few dozen chapters (~2 min); if a
large personal vault is added, revisit and hash files for incremental re-ingest.

Exit codes: 0 indexed, 2 no notes found (an existing index is left alone).
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

from core import embeddings, vectorstore
from core.chunker import chunk_markdown
from core.config import settings

NO_NOTES = 2


def collect(roots: dict[str, Path]):
    chunks = []
    for label, root in roots.items():
        if not root.exists():
            print(f"  ! root {label} -> {root} does not exist, skipping")
            continue
        files = sorted(root.rglob("*.md"))
        kept = 0
        for path in files:
            if path.name in settings.skip_files:
                continue
            c, _questions = chunk_markdown(
                path,
                label,
                max_chars=settings.max_chunk_chars,
                overlap=settings.chunk_overlap_chars,
            )
            chunks.extend(c)
            kept += 1
        print(f"  {label}: {kept} files -> {len(chunks)} chunks so far")
    return chunks


def main() -> int:
    t0 = time.time()
    print(f"Roots: {', '.join(f'{k}={v}' for k, v in settings.corpus_roots.items())}")
    chunks = collect(settings.corpus_roots)
    if not chunks:
        print("No notes to index. Add your own .md files to the notes folder,")
        print("or try the sample: set CORPUS_ROOTS=sample=samples in .env.")
        return NO_NOTES

    print(f"Embedding {len(chunks)} chunks with {settings.embed_model} ...")
    vectors = embeddings.embed_passages([c.text for c in chunks])

    col = vectorstore.get_collection(reset=True)
    vectorstore.add(
        col,
        ids=[c.id for c in chunks],
        documents=[c.text for c in chunks],
        embeddings=vectors,
        metadatas=[c.metadata() for c in chunks],
    )
    print(f"Indexed {col.count()} chunks in {time.time() - t0:.1f}s -> {settings.chroma_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
