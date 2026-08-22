"""Measure retrieval quality before trusting any generated answer.

Each chapter ends with a `[!question]` callout of self-assessment MCQs, and
`31 - Jawapan.md` holds the answer key — so we know, for free, which chapter
every question belongs to. The test: embed a question stem, retrieve top-k,
and check that the correct BAB appears among the hits.

The PDF->md conversion scrambled the option blocks relative to their stems, so
only the numbered stems are used; the options are ignored.
"""
from __future__ import annotations

import random
import re
import sys
from pathlib import Path

from core import embeddings, vectorstore
from core.chunker import chunk_markdown
from core.config import settings

STEM_RE = re.compile(r"^\s*(\d+)\.\s+(.{25,})$")
TARGET_HIT_RATE = 0.80


def question_stems(md_dir: Path) -> list[tuple[str, str]]:
    """-> [(bab, stem_text)]"""
    out = []
    for path in sorted(md_dir.glob("BAB *.md")):
        _chunks, questions = chunk_markdown(path, "insurance")
        for q in questions:
            if not q.bab:
                continue
            for line in q.text.splitlines():
                m = STEM_RE.match(line)
                if m and not line.strip().startswith("-"):
                    out.append((q.bab, m.group(2).strip()))
    return out


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sample_size = int(sys.argv[1]) if len(sys.argv) > 1 else 30

    stems = question_stems(Path("md"))
    if not stems:
        print("No question stems found.")
        return 1
    random.seed(0)  # stable set, so hit-rate changes mean the index changed
    sample = random.sample(stems, min(sample_size, len(stems)))

    col = vectorstore.get_collection()
    if col.count() == 0:
        print("Index is empty — run `python ingest.py` first.")
        return 1

    hits = 0
    misses = []
    for bab, stem in sample:
        results = vectorstore.query(
            col, embeddings.embed_query(stem), settings.top_k, {"root": "insurance"}
        )
        found = {r["meta"].get("bab") for r in results}
        if bab in found:
            hits += 1
        else:
            misses.append((bab, sorted(x for x in found if x), stem[:70]))

    rate = hits / len(sample)
    print(f"\nchapter hit-rate: {hits}/{len(sample)} = {rate:.0%}  (k={settings.top_k})")
    if misses:
        print(f"\n{len(misses)} misses:")
        for bab, found, stem in misses[:10]:
            print(f"  BAB {bab} expected, got {found} :: {stem}...")
    print("\nPASS" if rate >= TARGET_HIT_RATE else f"\nFAIL (target {TARGET_HIT_RATE:.0%})")
    return 0 if rate >= TARGET_HIT_RATE else 1


if __name__ == "__main__":
    sys.exit(main())
