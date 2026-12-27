"""Performance logging tests. No network: every model reply is fake.

    python -m unittest discover -s tests -t . -v
"""
from __future__ import annotations

import contextlib
import dataclasses
import io
import json
import tempfile
import threading
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from PIL import Image

import perf_benchmark
import perf_report
from core import embeddings, llm, perf, rag, scan

SECRET = "RAHSIA-7731"
HITS = [{"text": SECRET, "meta": {"heading_path": "BAB 01"}, "distance": 0.123456}]


def fake_client(text: str = SECRET, error: Exception | None = None):
    def create(**_kwargs):
        if error:
            raise error
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=text))],
            usage=SimpleNamespace(
                prompt_tokens=100,
                completion_tokens=20,
                prompt_cache_hit_tokens=64,
                completion_tokens_details=SimpleNamespace(reasoning_tokens=5),
            ),
        )

    return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))


class PerfCase(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name) / "logs"
        model = mock.Mock()
        model.encode.return_value.tolist.return_value = [0.1]
        loader = mock.Mock(return_value=model)
        loader.cache_info.side_effect = lambda: SimpleNamespace(currsize=int(loader.called))
        self.client = mock.Mock(return_value=fake_client())
        for patch in (
            mock.patch.object(perf, "LOG_DIR", self.dir),
            mock.patch.object(perf, "_seen_request", False),
            mock.patch.object(perf, "_warned", False),
            mock.patch.object(embeddings, "_model", loader),
            mock.patch.object(llm, "_client", self.client),
            mock.patch.object(rag.vectorstore, "get_collection"),
            mock.patch.object(rag.vectorstore, "query", return_value=HITS),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def rows(self, source: str = "usage") -> list[dict]:
        files = sorted(self.dir.glob(f"*/{source}.jsonl"))
        return [json.loads(line) for f in files for line in f.read_text("utf-8").splitlines()]

    def ask(self, kind: str = "typed", work=None) -> perf.Trace:
        trace = perf.Trace(kind, "ms")
        trace.wrap(work or (lambda: rag.answer(SECRET, lang="ms")))()
        trace.finish()
        return trace


class LoggingTests(PerfCase):
    def test_typed_stages_tokens_and_cold_flag(self) -> None:
        self.ask()
        self.ask()
        first, second = self.rows()
        self.assertEqual(set(first["stages_ms"]), {"model_load", "embed", "vector_search", "answer_call"})
        self.assertNotIn("model_load", second["stages_ms"])
        self.assertEqual((first["cold"], second["cold"]), (True, False))
        self.assertEqual(second["answer_prompt_tokens"], 100)
        self.assertEqual(second["answer_cached_tokens"], 64)
        self.assertEqual(second["answer_reasoning_tokens"], 5)
        self.assertEqual(second["best_distance"], 0.1235)
        self.assertEqual(second["settings"]["lang"], "ms")
        self.assertGreaterEqual(second["total_ms"] + 1, sum(second["stages_ms"].values()))

    def test_scan_logs_both_calls(self) -> None:
        self.ask("scan", lambda: scan.scan(Image.new("RGB", (50, 50)), "ms"))
        row = self.rows()[0]
        self.assertTrue({"image_prep", "vision_call", "answer_call"} <= set(row["stages_ms"]))
        self.assertIn("vision_prompt_tokens", row)

    def test_scan_without_text_is_not_counted_as_answered(self) -> None:
        self.client.return_value = fake_client("TIADA TEKS")
        self.ask("scan", lambda: scan.scan(Image.new("RGB", (50, 50)), "ms"))
        self.assertEqual(self.rows()[0]["outcome"], "no_text")

    def test_no_text_content_in_logs(self) -> None:
        self.ask()
        self.ask("scan", lambda: scan.scan(Image.new("RGB", (50, 50)), "ms"))
        self.client.return_value = fake_client(error=ValueError(SECRET))
        trace = perf.Trace("typed", "ms")
        with self.assertRaises(ValueError) as caught:
            trace.wrap(lambda: rag.answer(SECRET))()
        trace.finish(caught.exception)
        raw = "".join(f.read_text("utf-8") for f in self.dir.glob("*/*.jsonl"))
        self.assertNotIn(SECRET, raw)
        last = self.rows()[-1]
        self.assertEqual((last["error_type"], last["error_stage"]), ("ValueError", "answer_call"))

    def test_write_failure_never_reaches_the_user(self) -> None:
        shown = []
        with mock.patch.object(perf, "_write", side_effect=OSError("disk full")):
            with contextlib.redirect_stderr(io.StringIO()):
                perf.Trace("typed").on_done(shown.append)("answer")
        self.assertEqual(shown, ["answer"])

    def test_off_switch(self) -> None:
        with mock.patch.object(perf, "settings", dataclasses.replace(perf.settings, perf_log=False)):
            self.ask()
        self.assertFalse(self.dir.exists())

    def test_run_past_midnight_stays_under_its_start_date(self) -> None:
        with mock.patch.object(perf, "RUN_STARTED", datetime(2026, 1, 1, 23, 59)):
            self.ask()
        self.assertEqual([d.name for d in self.dir.iterdir()], ["2026-01-01"])

    def test_parallel_requests_do_not_share_stages(self) -> None:
        gate = threading.Barrier(2)

        def work(name: str) -> None:
            with perf.stage(name):
                gate.wait(5)

        traces = [perf.Trace("typed"), perf.Trace("scan")]
        threads = [
            threading.Thread(target=t.wrap(lambda n=n: work(n))) for t, n in zip(traces, ("a", "b"))
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(10)
        self.assertEqual([list(t.stages) for t in traces], [["a"], ["b"]])

    def test_pipeline_works_without_a_trace(self) -> None:
        self.assertEqual(rag.answer("x").sources, ["BAB 01"])
        self.assertFalse(self.dir.exists())


def row(kind="typed", total=2000.0, cold=False, outcome="ok", run="r1", top_k=6, **stages) -> dict:
    return {
        "run": run, "kind": kind, "outcome": outcome, "cold": cold, "total_ms": total,
        "stages_ms": stages, "settings": {"top_k": top_k, "commit": "abc"},
    }


class ReportTests(PerfCase):
    def put(self, date: str, rows: list[dict], source: str = "usage") -> None:
        (self.dir / date).mkdir(parents=True, exist_ok=True)
        with open(self.dir / date / f"{source}.jsonl", "a", encoding="utf-8") as f:
            f.writelines(json.dumps(r) + "\n" for r in rows)

    def report(self, *argv: str) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = perf_report.main(list(argv))
        return code, out.getvalue()

    def test_dates_stay_apart_and_all_combines_them(self) -> None:
        self.put("2026-01-01", [row(run="old")])
        self.put("2026-01-02", [row(run="new-a"), row(run="new-b")])
        _, latest = self.report()
        self.assertNotIn("run old", latest)
        self.assertIn("run new-a", latest)
        self.assertIn("run new-b", latest)
        self.assertTrue((self.dir / "2026-01-02" / "report.txt").exists())
        self.assertIn("run old", self.report("--date", "2026-01-01")[1])
        self.assertIn("run old", self.report("--all")[1])
        self.assertTrue((self.dir / "report-all.txt").exists())

    def test_known_numbers(self) -> None:
        rows = [row(total=t, answer_call=t / 2) for t in range(100, 2100, 100)]
        self.assertEqual(perf_report.p95([r["total_ms"] for r in rows]), 1900)
        stats = {s[0]: s[1:] for s in perf_report.stage_stats(rows)}
        self.assertEqual(stats["answer_call"], (525.0, 950.0, 0.5))
        self.assertEqual(stats["other"][2], 0.5)

    def test_suggestions_need_enough_data_and_are_ranked(self) -> None:
        slow = row(answer_call=1500, vector_search=300)
        cold = row(cold=True, total=9000, model_load=7000, answer_call=1500)
        self.assertIn("not enough data (19 of 20", "\n".join(perf_report.suggestions([slow] * 19)))
        text = "\n".join(perf_report.suggestions([cold] + [slow] * 19))
        order = [text.index(s) for s in ("model_load", "answer_call", "vector_search")]
        self.assertEqual(order, sorted(order))

    def test_benchmark_stays_separate_from_use(self) -> None:
        self.put("2026-01-01", [row()] * 19)
        self.put("2026-01-01", [row()] * 19, "benchmark")
        self.assertEqual(self.report()[1].count("not enough data (19 of 20"), 2)

    def test_compare_groups_by_setting(self) -> None:
        self.put("2026-01-01", [row(top_k=4, total=1000), row(top_k=6, total=3000)])
        code, text = self.report("--compare", "TOP_K")
        self.assertEqual(code, 0)
        self.assertIn("1.00s", text)
        self.assertIn("3.00s", text)
        self.assertEqual(self.report("--compare", "nope")[0], 1)

    def test_damaged_lines_and_missing_logs(self) -> None:
        self.assertEqual(self.report()[0], 1)
        self.put("2026-01-01", [row()])
        with open(self.dir / "2026-01-01" / "usage.jsonl", "a", encoding="utf-8") as f:
            f.write('{"run": "cut\n[]\n')
        self.assertIn("Skipped 2 unreadable", self.report()[1])
        self.assertEqual(self.report("--date", "2025-01-01")[0], 1)


class BenchmarkTests(PerfCase):
    def bench(self, *argv: str) -> int:
        fake_settings = dataclasses.replace(perf_benchmark.settings, api_key="fake", perf_log=True)
        out = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
        with mock.patch.object(perf_benchmark, "settings", fake_settings), contextlib.redirect_stdout(out):
            return perf_benchmark.main(list(argv))

    def test_default_run_is_enough_for_typed_suggestions(self) -> None:
        self.assertEqual(self.bench(), 0)
        rows = self.rows("benchmark")
        self.assertEqual([r["kind"] for r in rows], ["typed"] * 20 + ["scan"] * 5)
        self.assertEqual(self.rows("usage"), [])
        text = "\n".join(perf_report.suggestions(rows))
        self.assertNotIn("typed: not enough", text)
        self.assertIn("scan: not enough data (5 of 20", text)

    def test_questions_are_fixed(self) -> None:
        self.assertEqual(perf_benchmark.pick_questions(20, 5), perf_benchmark.pick_questions(20, 5))
        self.assertEqual(perf_benchmark.pick_questions(3, 5)[1], perf_benchmark.pick_questions(20, 5)[1])

    def test_stops_after_repeated_failures(self) -> None:
        self.client.return_value = fake_client(error=ConnectionError("down"))
        self.assertEqual(self.bench(), 1)
        self.assertEqual(len(self.rows("benchmark")), 3)


if __name__ == "__main__":
    unittest.main()
