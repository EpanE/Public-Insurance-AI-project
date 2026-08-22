"""Run blocking work off the UI thread.

tkinter is not thread-safe: widgets may only be touched from the thread that
created them. The obvious shortcut — having the worker call `widget.after(0,
...)` itself — is itself a cross-thread Tcl call, and raises
`RuntimeError: main thread is not in main loop` whenever the main thread is
driving the UI with `update()` rather than sitting in `mainloop()`. So the
worker only ever touches a `queue`, and a poller that was scheduled from the UI
thread picks the result up. Exceptions travel back the same way instead of
dying silently in the worker.
"""
from __future__ import annotations

import queue
import threading
from typing import Callable

POLL_MS = 40


def run_async(
    widget,
    work: Callable[[], object],
    on_done: Callable[[object], None],
    on_error: Callable[[Exception], None] | None = None,
    busy: Callable[[bool], None] | None = None,
    poll_ms: int = POLL_MS,
) -> None:
    """Call from the UI thread. `work` runs on a daemon thread; `on_done` (or
    `on_error`) runs back on the UI thread."""
    if busy:
        busy(True)

    box: queue.Queue = queue.Queue(maxsize=1)

    def worker() -> None:
        try:
            box.put(work())
        except Exception as exc:  # surfaced in the UI, not swallowed
            box.put(exc)

    def deliver(result: object) -> None:
        if busy:
            busy(False)
        if isinstance(result, Exception):
            if on_error:
                on_error(result)
            else:
                raise result
        else:
            on_done(result)

    def poll() -> None:
        try:
            result = box.get_nowait()
        except queue.Empty:
            if widget.winfo_exists():
                widget.after(poll_ms, poll)
            return  # window closed mid-call: nothing left to deliver to
        if widget.winfo_exists():
            deliver(result)

    threading.Thread(target=worker, daemon=True).start()
    widget.after(poll_ms, poll)
