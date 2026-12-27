"""Turn the performance logs into a plain-text report.

    python perf_report.py                    latest date  -> logs/<date>/report.txt
    python perf_report.py --date 2026-12-27  that date
    python perf_report.py --all              every date   -> logs/report-all.txt
    python perf_report.py --compare TOP_K    group by a setting -> logs/compare-top_k.txt

Real use and benchmark rows are never mixed. Suggestions come from the fixed
rules in `RULES`, and only for a path with at least MIN_SAMPLES answered
requests.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from datetime import datetime
from pathlib import Path
from statistics import median

from core import perf

MIN_SAMPLES = 20
SOURCES = ("usage", "benchmark")
KINDS = ("startup", "typed", "scan", "clipboard")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")

# stage -> (minimum median ms, minimum share of total wait, what to try)
RULES: dict[str, tuple[float, float, str]] = {
    "answer_call": (1000, 0.40, "Stream the answer so text appears sooner, cap its length, or lower TOP_K."),
    "vision_call": (1000, 0.25, "Try a lower MAX_IMAGE_EDGE and check the text is still read correctly."),
    "model_load": (1000, 0.0, "Load the embedding model in the background once the window is open."),
    "imports": (2000, 0.0, "Import the heavy libraries after the window is shown."),
    "window": (1000, 0.0, "Look for slow work while the window is being built."),
    "vector_search": (100, 0.0, "Keep the ChromaDB client open instead of reopening it per question."),
    "embed": (150, 0.0, "Try a smaller EMBED_MODEL or a GPU. Re-run ingest.py and eval_retrieval.py after."),
    "screen_capture": (250, 0.0, "Shorten the 0.12 s pause in grab_region if captures stay clean."),
    "image_prep": (150, 0.0, "Try a lower MAX_IMAGE_EDGE or a faster resize filter."),
    "render": (200, 0.0, "Check how long the chat list takes to lay out as it grows."),
}
ONCE_PER_LAUNCH = {"model_load", "imports", "window"}


# ---------- reading ----------


def log_dates() -> list[str]:
    if not perf.LOG_DIR.is_dir():
        return []
    return sorted(
        d.name for d in perf.LOG_DIR.iterdir() if DATE_RE.fullmatch(d.name) and any(d.glob("*.jsonl"))
    )


def load(dates: list[str]) -> tuple[dict[str, list[dict]], int]:
    """-> ({source: rows}, unreadable line count). A crash can cut a line short;
    that must not hide the rest of the day."""
    rows: dict[str, list[dict]] = {s: [] for s in SOURCES}
    bad = 0
    for date in dates:
        for source in SOURCES:
            path = perf.LOG_DIR / date / f"{source}.jsonl"
            if not path.exists():
                continue
            for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
                try:
                    row = json.loads(line)
                    row["kind"], row["run"], row["total_ms"], row["stages_ms"], row["settings"]
                except (ValueError, KeyError, TypeError):
                    bad += 1
                    continue
                row["date"] = date
                rows[source].append(row)
    return rows, bad


# ---------- numbers ----------


def p95(values: list[float]) -> float:
    """Nearest-rank, so it is always a time that really happened."""
    ordered = sorted(values)
    return ordered[math.ceil(0.95 * len(ordered)) - 1]


def secs(ms: float) -> str:
    return f"{ms / 1000:.2f}s"


def stage_stats(rows: list[dict]) -> list[tuple[str, float, float, float]]:
    """-> [(stage, median, p95, share of total wait)], biggest share first.
    `other` is wait no stage covers, such as the UI polling for the result."""
    values: dict[str, list[float]] = {}
    for r in rows:
        for name, ms in r["stages_ms"].items():
            values.setdefault(name, []).append(ms)
        values.setdefault("other", []).append(max(0.0, r["total_ms"] - sum(r["stages_ms"].values())))
    total = sum(r["total_ms"] for r in rows) or 1.0
    stats = [(n, median(v), p95(v), sum(v) / total) for n, v in values.items()]
    return sorted(stats, key=lambda s: -s[3])


# ---------- report ----------


def _stage_table(rows: list[dict]) -> list[str]:
    totals = [r["total_ms"] for r in rows]
    lines = [f"    {'stage':<16}{'median':>10}{'p95':>10}{'share':>8}"]
    for name, med, slow, share in stage_stats(rows):
        lines.append(f"    {name:<16}{secs(med):>10}{secs(slow):>10}{share:>8.0%}")
    lines.append(f"    {'TOTAL WAIT':<16}{secs(median(totals)):>10}{secs(p95(totals)):>10}")
    return lines


def _token_lines(rows: list[dict]) -> list[str]:
    lines = []
    for call in ("vision", "answer"):
        used = [r for r in rows if f"{call}_prompt_tokens" in r]
        if not used:
            continue
        mid = {
            k: median(r.get(f"{call}_{k}_tokens", 0) for r in used)
            for k in ("prompt", "cached", "completion", "reasoning")
        }
        lines.append(
            f"  Tokens, {call} call (median): {mid['prompt']:,.0f} in ({mid['cached']:,.0f} cached), "
            f"{mid['completion']:,.0f} out ({mid['reasoning']:,.0f} reasoning)"
        )
    return lines


def _kind_section(kind: str, rows: list[dict]) -> list[str]:
    ok = [r for r in rows if r.get("outcome") == "ok"]
    errors = [r for r in rows if r.get("outcome") == "error"]
    empty = len(rows) - len(ok) - len(errors)
    lines = [
        "",
        f"[{kind}]  {len(rows)} logged, {len(ok)} ok, {len(errors)} failed"
        + (f", {empty} with no text or notes found" if empty else ""),
    ]
    cold = [r for r in ok if r.get("cold")]
    warm = [r for r in ok if not r.get("cold")]
    if warm:
        lines += ["  Each launch:" if kind == "startup" else "  Normal requests:"] + _stage_table(warm)
    if cold:
        lines += [f"  First request after launch ({len(cold)}, kept separate):"] + _stage_table(cold)
    lines += _token_lines(ok)
    distances = [r["best_distance"] for r in ok if "best_distance" in r]
    if distances:
        lines.append(f"  Closest note distance (median, lower is better): {median(distances):.3f}")
    counts: dict[str, int] = {}
    for r in errors:
        key = f"{r.get('error_type')} in {r.get('error_stage') or 'unknown stage'}"
        counts[key] = counts.get(key, 0) + 1
    for key, n in sorted(counts.items(), key=lambda kv: -kv[1]):
        lines.append(f"  Error x{n}: {key}")
    return lines


def suggestions(rows: list[dict]) -> list[str]:
    """Ranked by median time cost, biggest first."""
    found: list[tuple[float, str]] = []
    waiting = []
    for kind in KINDS:
        ok = [r for r in rows if r["kind"] == kind and r.get("outcome") == "ok"]
        if not ok:
            continue
        if len(ok) < MIN_SAMPLES:
            waiting.append(f"  {kind}: not enough data ({len(ok)} of {MIN_SAMPLES} requests)")
            continue
        warm = [r for r in ok if not r.get("cold")]
        cold = [r for r in ok if r.get("cold")]
        stats = stage_stats(warm) if warm else []
        # The model only loads on a first request, so its cost is read from there.
        stats += [s for s in (stage_stats(cold) if cold else []) if s[0] == "model_load"]
        for name, med, _slow, share in stats:
            if name not in RULES:
                continue
            min_ms, min_share, advice = RULES[name]
            if med < min_ms or share < min_share:
                continue
            when = "once per launch" if name in ONCE_PER_LAUNCH else "every request"
            found.append((med, f"{kind} / {name}: {secs(med)} {when}, {share:.0%} of that wait.\n     {advice}"))
    found.sort(key=lambda f: -f[0])
    lines = [f"  {i}. {text}" for i, (_ms, text) in enumerate(found, 1)]
    if not found and len(waiting) == 0:
        lines.append("  Nothing stands out.")
    return lines + waiting


def _runs(rows: list[dict]) -> list[str]:
    runs: dict[tuple[str, str], list[dict]] = {}
    for r in rows:
        runs.setdefault((r["date"], r["run"]), []).append(r)
    lines = ["Runs:"]
    for (date, run), group in sorted(runs.items()):
        requests = [r for r in group if r["kind"] != "startup"]
        ok = [r["total_ms"] for r in requests if r.get("outcome") == "ok"]
        commit = group[0]["settings"].get("commit", "?")
        wait = f", median wait {secs(median(ok))}" if ok else ""
        lines.append(f"  {date}  run {run}  code {commit}  {len(requests)} requests{wait}")
    return lines


def _varying(rows: list[dict], ignore: str | None = None) -> list[str]:
    seen: dict[str, set[str]] = {}
    for r in rows:
        if r["kind"] == "startup":
            continue
        for key, value in r["settings"].items():
            seen.setdefault(key, set()).add(str(value))
    return [k for k, values in seen.items() if len(values) > 1 and k != ignore]


def _header(title: str, bad: int) -> list[str]:
    lines = [title, f"Written {datetime.now():%Y-%m-%d %H:%M}. Times are what the user waited."]
    if bad:
        lines.append(f"Skipped {bad} unreadable log line(s).")
    return lines


def build_report(title: str, rows_by_source: dict[str, list[dict]], bad: int = 0) -> str:
    lines = _header(title, bad)
    for source in SOURCES:
        rows = rows_by_source.get(source) or []
        if not rows:
            continue
        lines += ["", "=" * 60, "REAL USE" if source == "usage" else "BENCHMARK", "=" * 60]
        lines += _runs(rows)
        mixed = _varying(rows)
        if mixed:
            lines.append(f"Note: settings changed between requests ({', '.join(mixed)}). Try --compare.")
        for kind in KINDS:
            group = [r for r in rows if r["kind"] == kind]
            if group:
                lines += _kind_section(kind, group)
        lines += ["", "What to change, biggest time cost first:"] + suggestions(rows)
    return "\n".join(lines) + "\n"


def build_comparison(field: str, rows_by_source: dict[str, list[dict]], bad: int = 0) -> str:
    lines = _header(f"Performance compared by {field}", bad)
    lines.append("First requests after launch are left out.")
    for source in SOURCES:
        for kind in KINDS[1:]:
            rows = [
                r
                for r in rows_by_source.get(source) or []
                if r["kind"] == kind and r.get("outcome") == "ok" and not r.get("cold")
            ]
            if not rows:
                continue
            groups: dict[str, list[dict]] = {}
            for r in rows:
                groups.setdefault(str(r["settings"].get(field)), []).append(r)
            lines += ["", f"[{source} / {kind}]", f"  {field:<32}{'requests':>9}{'median':>9}{'p95':>9}"]
            for value, group in sorted(groups.items()):
                totals = [r["total_ms"] for r in group]
                few = "  (few)" if len(group) < MIN_SAMPLES - 1 else ""
                lines.append(f"  {value:<32}{len(group):>9}{secs(median(totals)):>9}{secs(p95(totals)):>9}{few}")
            mixed = _varying(rows, ignore=field)
            if mixed:
                lines.append(f"  Not a clean comparison, these also changed: {', '.join(mixed)}")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Report on the performance logs.")
    which = parser.add_mutually_exclusive_group()
    which.add_argument("--date", help="one date, YYYY-MM-DD")
    which.add_argument("--all", action="store_true", help="every date")
    parser.add_argument("--compare", metavar="SETTING", help="e.g. TOP_K, MAX_IMAGE_EDGE, LLM_MODEL, commit")
    args = parser.parse_args(argv)

    dates = log_dates()
    if not dates:
        print(f"No logs yet in {perf.LOG_DIR}. Use the app first, or run perf_benchmark.py.")
        return 1
    if args.date and args.date not in dates:
        print(f"No logs for {args.date}. Dates with logs: {', '.join(dates)}")
        return 1

    if args.date:
        chosen = [args.date]
    elif args.all or args.compare:
        chosen = dates
    else:
        chosen = dates[-1:]
    rows, bad = load(chosen)

    if args.compare:
        field = args.compare.lower()
        known = sorted({k for group in rows.values() for r in group for k in r["settings"]})
        if field not in known:
            print(f"Unknown setting {args.compare}. Choose from: {', '.join(known)}")
            return 1
        text = build_comparison(field, rows, bad)
        folder: Path = perf.LOG_DIR / args.date if args.date else perf.LOG_DIR
        out = folder / f"compare-{field}.txt"
    elif args.all:
        text = build_report(f"Performance report, {chosen[0]} to {chosen[-1]}", rows, bad)
        out = perf.LOG_DIR / "report-all.txt"
    else:
        text = build_report(f"Performance report, {chosen[0]}", rows, bad)
        out = perf.LOG_DIR / chosen[0] / "report.txt"

    out.write_text(text, encoding="utf-8")
    print(text)
    print(f"Saved to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
