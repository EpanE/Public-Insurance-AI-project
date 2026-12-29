"""Measure retrieval quality before trusting any generated answer.

A question file lists questions and the section heading each one belongs to:

    [{"section": "2 Penyejatan", "question": "Apakah yang berlaku semasa ..."}]

The test: embed a question, retrieve top-k, and check that a passage from the
right section is among the hits. The default file matches the sample note, so
index that first (CORPUS_ROOTS=sample=samples). For your own notes:

    python eval_retrieval.py --questions my_questions.json
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

from core import embeddings, vectorstore
from core.config import PROJECT_ROOT, settings

SAMPLE_QUESTIONS = PROJECT_ROOT / "samples" / "soalan.json"
TARGET_HIT_RATE = 0.80


def load_questions(path: Path = SAMPLE_QUESTIONS) -> list[tuple[str, str]]:
    """-> [(section, question)]"""
    rows = json.loads(path.read_text(encoding="utf-8"))
    return [(row["section"], row["question"]) for row in rows]


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Check retrieval against known sections.")
    parser.add_argument("size", nargs="?", type=int, default=30, help="questions to sample")
    parser.add_argument("--questions", type=Path, default=SAMPLE_QUESTIONS)
    args = parser.parse_args(argv)

    questions = load_questions(args.questions)
    if not questions:
        print("No questions found.")
        return 1
    random.seed(0)  # stable set, so hit-rate changes mean the index changed
    sample = random.sample(questions, min(args.size, len(questions)))

    col = vectorstore.get_collection()
    if col.count() == 0:
        print("Index is empty. Run `python ingest.py` first.")
        return 1

    hits = 0
    misses = []
    for section, question in sample:
        results = vectorstore.query(col, embeddings.embed_query(question), settings.top_k)
        found = [r["meta"].get("heading_path", "") for r in results]
        if any(section in path.split(" > ") for path in found):
            hits += 1
        else:
            misses.append((section, found, question[:70]))

    rate = hits / len(sample)
    print(f"\nsection hit-rate: {hits}/{len(sample)} = {rate:.0%}  (k={settings.top_k})")
    if misses:
        print(f"\n{len(misses)} misses:")
        for section, found, question in misses[:10]:
            print(f"  {section} expected, got {found} :: {question}...")
    print("\nPASS" if rate >= TARGET_HIT_RATE else f"\nFAIL (target {TARGET_HIT_RATE:.0%})")
    return 0 if rate >= TARGET_HIT_RATE else 1


if __name__ == "__main__":
    sys.exit(main())
