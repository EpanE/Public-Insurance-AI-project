"""Run a fixed set of questions through the real pipeline and log the timings.

    python perf_benchmark.py                 20 typed questions + 5 scans
    python perf_benchmark.py --typed 5 --scans 1

Costs money: one paid DeepSeek call per typed question and two per scan. The
questions are the same every run, so runs before and after a change can be
compared. To try a setting without editing .env, set it for one run:

    $env:TOP_K = "4"; python perf_benchmark.py; Remove-Item Env:TOP_K

Results go to logs/<date>/benchmark.jsonl, apart from real use. There is no
window here, so screen capture and drawing the answer are not included.
"""
from __future__ import annotations

import argparse
import random
import sys
import textwrap

from PIL import Image, ImageDraw, ImageFont

from core import perf, rag, scan
from core.config import PROJECT_ROOT, settings
from eval_retrieval import question_stems

FONT = PROJECT_ROOT / "assets" / "fonts" / "Figtree-Variable.ttf"
MAX_FAILURES_IN_A_ROW = 3


def pick_questions(typed: int, scans: int) -> tuple[list[str], list[str]]:
    """Same questions every run. Each list is drawn on its own, so changing one
    count does not change the other list."""
    stems = [stem for _bab, stem in question_stems(PROJECT_ROOT / "md")]
    return (
        random.Random(0).sample(stems, min(typed, len(stems))),
        random.Random(1).sample(stems, min(scans, len(stems))),
    )


def question_image(text: str) -> Image.Image:
    """The question as it might look inside the scan box."""
    image = Image.new("RGB", (1000, 400), "white")
    ImageDraw.Draw(image).multiline_text(
        (40, 40), textwrap.fill(text, 60), fill="black", font=ImageFont.truetype(str(FONT), 28), spacing=12
    )
    return image


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Benchmark the chatbot (paid API calls).")
    parser.add_argument("--typed", type=int, default=20)
    parser.add_argument("--scans", type=int, default=5)
    args = parser.parse_args(argv)
    if args.typed < 0 or args.scans < 0:
        parser.error("counts cannot be negative")
    if not settings.perf_log:
        print("PERF_LOG is off, so nothing would be recorded. Turn it on first.")
        return 1
    settings.require_api_key()

    typed, scans = pick_questions(args.typed, args.scans)
    lang = settings.default_lang
    jobs = [("typed", lambda q=q: rag.answer(q, lang=lang)) for q in typed]
    jobs += [("scan", lambda im=question_image(q): scan.scan(im, lang)) for q in scans]
    print(f"{len(jobs)} requests, up to {len(typed) + 2 * len(scans)} paid DeepSeek calls.")

    failed = in_a_row = 0
    for i, (kind, work) in enumerate(jobs, 1):
        trace = perf.Trace(kind, lang, source="benchmark")
        try:
            trace.wrap(work)()
        except Exception as exc:
            trace.finish(exc)
            failed += 1
            in_a_row += 1
            print(f"  {i}/{len(jobs)} {kind}: FAILED {type(exc).__name__}: {exc}")
            if in_a_row == MAX_FAILURES_IN_A_ROW:
                print("Stopping: too many failures in a row.")
                break
            continue
        trace.finish()
        in_a_row = 0
        print(f"  {i}/{len(jobs)} {kind}: ok")

    print("Done. Run `python perf_report.py` to see the results.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
