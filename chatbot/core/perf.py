"""Performance log: how long each request took, stage by stage.

One JSON line per request goes to `logs/<date>/usage.jsonl` (or
`benchmark.jsonl` for `perf_benchmark.py`). The date is the day the program was
started, so a run that crosses midnight stays in one folder, and `run` tells
launches on the same day apart. Read the logs with `perf_report.py`.

Only timings, sizes and settings are written, never question, answer or scanned
text: a scan can contain anything that was on screen. Errors are logged as type
and stage for the same reason, since their messages can quote the request.

Pipeline code calls `stage()` and `note()` without knowing who is measuring.
Both apply to the trace active on the current thread, and do nothing when there
is none (ingest, eval).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime
from functools import lru_cache
from typing import Any, Callable, Iterator

from core.config import PROJECT_ROOT, settings

LOG_DIR = PROJECT_ROOT / "logs"
RUN_STARTED = datetime.now()
RUN_ID = f"{RUN_STARTED:%H%M%S}-{os.getpid()}"

_current: ContextVar["Trace | None"] = ContextVar("perf_trace", default=None)
_seen_request = False
_warned = False


class Trace:
    """Timings of one request, from the user's click to the answer on screen."""

    def __init__(
        self,
        kind: str,
        lang: str | None = None,
        source: str = "usage",
        started: float | None = None,
    ) -> None:
        global _seen_request
        self.kind = kind
        self.lang = lang
        self.source = source
        self.stages: dict[str, float] = {}
        self.fields: dict[str, Any] = {"cold": False}
        self.failed_stage: str | None = None
        self._finished = False
        if kind != "startup":
            self.fields["cold"] = not _seen_request
            _seen_request = True
        self._t0 = time.perf_counter() if started is None else started

    @contextmanager
    def stage(self, name: str) -> Iterator[None]:
        """Stages must not nest, or their shares would add up to over 100%."""
        t = time.perf_counter()
        try:
            yield
        except Exception:
            self.failed_stage = self.failed_stage or name
            raise
        finally:
            self.add_ms(name, (time.perf_counter() - t) * 1000)

    def add_ms(self, name: str, ms: float) -> None:
        self.stages[name] = self.stages.get(name, 0.0) + ms

    def wrap(self, work: Callable[[], Any]) -> Callable[[], Any]:
        """`work`, with this trace active on whichever thread runs it."""

        def run() -> Any:
            token = _current.set(self)
            try:
                return work()
            finally:
                _current.reset(token)

        return run

    def on_done(self, show: Callable[[Any], None]) -> Callable[[Any], None]:
        """`show`, timed as the render stage, then the trace is written."""

        def run(result: Any) -> None:
            try:
                with self.stage("render"):
                    show(result)
            except Exception as exc:
                self.finish(exc)
                raise
            self.finish()

        return run

    def on_error(self, show: Callable[[Exception], None]) -> Callable[[Exception], None]:
        def run(exc: Exception) -> None:
            self.finish(exc)
            show(exc)

        return run

    def finish(self, error: Exception | None = None) -> None:
        """Write the row. Never raises: a full disk must not cost an answer."""
        global _warned
        if self._finished:
            return
        self._finished = True
        total_ms = (time.perf_counter() - self._t0) * 1000
        if not settings.perf_log:
            return
        try:
            _write(self.source, self._row(total_ms, error))
        except Exception as exc:
            if not _warned:
                _warned = True
                print(f"[perf] log not written: {type(exc).__name__}", file=sys.stderr)

    def _row(self, total_ms: float, error: Exception | None) -> dict[str, Any]:
        row: dict[str, Any] = {
            "run": RUN_ID,
            "run_started": RUN_STARTED.isoformat(timespec="seconds"),
            "time": datetime.now().isoformat(timespec="seconds"),
            "kind": self.kind,
            "outcome": "ok",
            "total_ms": round(total_ms, 1),
            "stages_ms": {name: round(ms, 1) for name, ms in self.stages.items()},
            **self.fields,
        }
        if error is not None:
            row["outcome"] = "error"
            row["error_type"] = type(error).__name__
            row["error_stage"] = self.failed_stage
        row["settings"] = {
            "llm_model": settings.llm_model,
            "vision_model": settings.vision_model,
            "embed_model": settings.embed_model,
            "top_k": settings.top_k,
            "max_image_edge": settings.max_image_edge,
            "lang": self.lang,
            "commit": _commit(),
        }
        return row


@contextmanager
def stage(name: str) -> Iterator[None]:
    trace = _current.get()
    if trace is None:
        yield
        return
    with trace.stage(name):
        yield


def note(**fields: Any) -> None:
    """Attach facts to the active trace. Sizes and counts only, never text."""
    trace = _current.get()
    if trace is not None:
        trace.fields.update(fields)


@lru_cache(maxsize=1)
def _commit() -> str:
    """Short commit id, with `-dirty` when the code has uncommitted edits."""
    try:
        out = subprocess.run(
            ["git", "describe", "--always", "--dirty", "--exclude=*"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            timeout=2,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return out.stdout.strip() or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def _write(source: str, row: dict[str, Any]) -> None:
    folder = LOG_DIR / f"{RUN_STARTED:%Y-%m-%d}"
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / f"{source}.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")
