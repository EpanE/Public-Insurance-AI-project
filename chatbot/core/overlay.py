"""Always-on-top scan box: park it over a question, press Scan, get an answer.

Built from plain tkinter widgets rather than customtkinter ones on purpose.
CustomTkinter applies its own scaling factor to widget geometry, and every
number in here has to be a real screen pixel — the capture rectangle handed to
`ImageGrab` is in the same virtual-screen coordinates that `winfo_rootx()`
reports, and a scaling factor applied to one but not the other grabs the wrong
region on any display that is not at 100%.

The middle of the box is painted in `TRANSPARENT_KEY`, which Windows renders as
a real hole: you can read the question through it and clicks pass to the window
underneath, so the box can sit on a page you are still scrolling.
"""
from __future__ import annotations

import ctypes
import sys
import time
import tkinter as tk

from PIL import Image, ImageGrab

from core import i18n, perf, prefs
from core import scan as scan_mod
from core.threading_util import run_async

TRANSPARENT_KEY = "#010203"  # any colour the visible chrome never uses
BORDER = 3
BAR_H = 34
MIN_W, MIN_H = 220, 140
GRIP = 16

BAR_BG = "#2E2B25"
BAR_FG = "#F9F4ED"
ACCENT = "#C67139"
ACCENT_DARK = "#8C491A"
PANEL_BG = "#F9F4ED"
PANEL_FG = "#201E1D"
MUTED = "#6B6357"


def enable_dpi_awareness() -> None:
    """Per-monitor-v2 awareness, so Tk and ImageGrab agree on what a pixel is.

    Must run before the first window exists. Harmless to call twice — Windows
    refuses once awareness is set, and customtkinter sets it at import time.
    """
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except (AttributeError, OSError):
        pass


class ResultPanel(tk.Toplevel):
    """Borderless, topmost answer sheet that follows the scan box."""

    def __init__(self, master: tk.Misc, lang: str) -> None:
        super().__init__(master)
        self.lang = lang
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.configure(bg=ACCENT)

        wrap = tk.Frame(self, bg=PANEL_BG)
        wrap.pack(fill="both", expand=True, padx=1, pady=1)

        bar = tk.Frame(wrap, bg=BAR_BG, height=26)
        bar.pack(fill="x")
        self.title_lbl = tk.Label(
            bar,
            text=i18n.t("answer", lang),
            bg=BAR_BG,
            fg=BAR_FG,
            font=("Segoe UI", 9, "bold"),
        )
        self.title_lbl.pack(side="left", padx=8)
        tk.Button(
            bar,
            text="X",
            command=self.hide,
            bg=BAR_BG,
            fg=BAR_FG,
            relief="flat",
            bd=0,
            activebackground=ACCENT,
            activeforeground="white",
            font=("Segoe UI", 9),
            cursor="hand2",
        ).pack(side="right", padx=4)
        for w in (bar, self.title_lbl):
            w.bind("<Button-1>", self._start_move)
            w.bind("<B1-Motion>", self._on_move)

        body = tk.Frame(wrap, bg=PANEL_BG)
        body.pack(fill="both", expand=True)
        self.text = tk.Text(
            body,
            wrap="word",
            bg=PANEL_BG,
            fg=PANEL_FG,
            relief="flat",
            font=("Segoe UI", 10),
            padx=10,
            pady=8,
            height=12,
            width=64,
            insertbackground=PANEL_FG,
        )
        scrollbar = tk.Scrollbar(body, command=self.text.yview)
        self.text.configure(yscrollcommand=scrollbar.set, state="disabled")
        scrollbar.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        self.text.tag_configure("muted", foreground=MUTED, font=("Segoe UI", 8))
        self.text.tag_configure("head", foreground=ACCENT_DARK, font=("Segoe UI", 9, "bold"))

        self.footer = tk.Label(
            wrap, text="", bg=PANEL_BG, fg=MUTED, anchor="w", font=("Segoe UI", 8)
        )
        self.footer.pack(fill="x", padx=10, pady=(0, 6))

        self.bind("<Escape>", lambda _e: self.hide())
        self.withdraw()

    # ---------- move ----------

    def _start_move(self, event: tk.Event) -> None:
        self._dx = event.x_root - self.winfo_rootx()
        self._dy = event.y_root - self.winfo_rooty()

    def _on_move(self, event: tk.Event) -> None:
        self.geometry(f"+{event.x_root - self._dx}+{event.y_root - self._dy}")

    # ---------- content ----------

    def set_lang(self, lang: str) -> None:
        self.lang = lang
        self.title_lbl.configure(text=i18n.t("answer", lang))

    def show_below(self, anchor: tk.Misc) -> None:
        self.update_idletasks()
        x = anchor.winfo_rootx()
        y = anchor.winfo_rooty() + anchor.winfo_height() + 6
        h = self.winfo_reqheight()
        if y + h > self.winfo_screenheight():
            y = max(0, anchor.winfo_rooty() - h - 6)
        self.geometry(f"+{x}+{y}")
        self.deiconify()
        self.lift()
        self.attributes("-topmost", True)

    def _write(self, chunks: list[tuple[str, str]]) -> None:
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        for content, tag in chunks:
            self.text.insert("end", content, tag or ())
        self.text.configure(state="disabled")
        self.text.see("1.0")

    def render(self, result: scan_mod.ScanResult) -> None:
        chunks: list[tuple[str, str]] = [(result.text.strip() + "\n", "")]
        if result.sources:
            chunks.append((f"\n{i18n.t('sources', self.lang)}\n", "head"))
            chunks.extend((f"  - {s}\n", "muted") for s in result.sources)
        if result.extracted:
            chunks.append((f"\n{i18n.t('read_on_screen', self.lang)}\n", "head"))
            chunks.append((result.extracted.strip() + "\n", "muted"))
        self._write(chunks)
        self.footer.configure(
            text=(
                f"{i18n.t('context_reset', self.lang)} - "
                f"{result.tokens:,} {i18n.t('tokens', self.lang)}"
            )
        )

    def render_error(self, exc: Exception) -> None:
        self._write([(f"[{i18n.t('error', self.lang)}] {type(exc).__name__}: {exc}\n", "")])
        self.footer.configure(text="")

    def render_busy(self) -> None:
        self._write([(i18n.t("scanning", self.lang) + "\n", "muted")])
        self.footer.configure(text="")

    def hide(self) -> None:
        self.withdraw()


class ScanOverlay(tk.Toplevel):
    def __init__(
        self,
        master: tk.Misc,
        lang: str | None = None,
        on_lang_change=None,
        on_result=None,
    ) -> None:
        super().__init__(master)
        self.lang = lang or prefs.get("lang")
        self.on_lang_change = on_lang_change
        self.on_result = on_result
        self.session = scan_mod.ScanSession()

        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.attributes("-transparentcolor", TRANSPARENT_KEY)
        self.configure(bg=ACCENT)
        self.geometry("560x360+220+220")

        # ---- top bar: move handle + controls ----
        bar = tk.Frame(self, bg=BAR_BG, height=BAR_H)
        bar.pack(fill="x", padx=BORDER, pady=(BORDER, 0))
        bar.pack_propagate(False)

        self.scan_btn = tk.Button(
            bar,
            text=i18n.t("scan", self.lang),
            command=self.on_scan,
            bg=ACCENT,
            fg="white",
            relief="flat",
            bd=0,
            padx=14,
            activebackground=ACCENT_DARK,
            activeforeground="white",
            font=("Segoe UI", 9, "bold"),
            cursor="hand2",
        )
        self.scan_btn.pack(side="left", padx=(6, 8), pady=5)

        self.lang_btn = tk.Button(
            bar,
            text=self.lang.upper(),
            command=self.toggle_lang,
            width=4,
            bg=BAR_BG,
            fg=BAR_FG,
            relief="flat",
            bd=0,
            activebackground=ACCENT,
            activeforeground="white",
            font=("Segoe UI", 9, "bold"),
            cursor="hand2",
        )
        self.lang_btn.pack(side="left", pady=5)

        self.status = tk.Label(
            bar,
            text=i18n.t("overlay_hint", self.lang),
            bg=BAR_BG,
            fg=MUTED,
            font=("Segoe UI", 8),
            anchor="w",
        )
        self.status.pack(side="left", fill="x", expand=True, padx=8)

        tk.Button(
            bar,
            text="X",
            command=self.close,
            bg=BAR_BG,
            fg=BAR_FG,
            relief="flat",
            bd=0,
            activebackground=ACCENT,
            activeforeground="white",
            font=("Segoe UI", 9),
            cursor="hand2",
        ).pack(side="right", padx=6, pady=5)

        for w in (bar, self.status):
            w.bind("<Button-1>", self._start_move)
            w.bind("<B1-Motion>", self._on_move)

        # ---- the hole: whatever shows through here is what gets captured ----
        self.capture = tk.Frame(self, bg=TRANSPARENT_KEY)
        self.capture.pack(fill="both", expand=True, padx=BORDER, pady=(0, BORDER))

        self.grip = tk.Frame(self, bg=ACCENT, width=GRIP, height=GRIP, cursor="size_nw_se")
        self.grip.place(relx=1.0, rely=1.0, anchor="se")
        self.grip.bind("<Button-1>", self._start_resize)
        self.grip.bind("<B1-Motion>", self._on_resize)

        self.panel = ResultPanel(self, self.lang)
        self.bind("<Escape>", lambda _e: self.close())

    # ---------- move / resize ----------

    def _start_move(self, event: tk.Event) -> None:
        self._dx = event.x_root - self.winfo_rootx()
        self._dy = event.y_root - self.winfo_rooty()

    def _on_move(self, event: tk.Event) -> None:
        self.geometry(f"+{event.x_root - self._dx}+{event.y_root - self._dy}")

    def _start_resize(self, event: tk.Event) -> None:
        self._rw, self._rh = self.winfo_width(), self.winfo_height()
        self._rx, self._ry = event.x_root, event.y_root

    def _on_resize(self, event: tk.Event) -> None:
        w = max(MIN_W, self._rw + event.x_root - self._rx)
        h = max(MIN_H, self._rh + event.y_root - self._ry)
        self.geometry(f"{w}x{h}")

    # ---------- language ----------

    def toggle_lang(self) -> None:
        self.set_lang("en" if self.lang == "ms" else "ms")
        prefs.save(lang=self.lang)
        if self.on_lang_change:
            self.on_lang_change(self.lang)

    def set_lang(self, lang: str) -> None:
        self.lang = lang
        self.lang_btn.configure(text=lang.upper())
        self.scan_btn.configure(text=i18n.t("scan", lang))
        self.status.configure(text=i18n.t("overlay_hint", lang))
        self.panel.set_lang(lang)

    # ---------- capture ----------

    def capture_bbox(self) -> tuple[int, int, int, int]:
        """Screen rectangle of the transparent hole, in virtual-screen pixels —
        the same coordinate space `ImageGrab.grab(bbox=...)` expects."""
        f = self.capture
        x, y = f.winfo_rootx(), f.winfo_rooty()
        return (x, y, x + f.winfo_width(), y + f.winfo_height())

    def grab_region(self) -> Image.Image:
        """Hide our own chrome, let the desktop repaint, then grab.

        The hole is genuinely transparent, but the border, bar and grip are not,
        and they sit inside the rectangle. Withdrawing is the only reliable way
        to keep them out of the image; the short pause gives the Windows
        compositor a frame to redraw whatever was underneath.
        """
        bbox = self.capture_bbox()
        panel_was_up = bool(self.panel.winfo_viewable())
        self.withdraw()
        self.panel.withdraw()
        self.update()
        time.sleep(0.12)
        try:
            return ImageGrab.grab(bbox=bbox, all_screens=True)
        finally:
            self.deiconify()
            self.attributes("-topmost", True)
            if panel_was_up:
                self.panel.deiconify()

    # ---------- actions ----------

    def _busy(self, busy: bool) -> None:
        self.scan_btn.configure(state="disabled" if busy else "normal")
        self.status.configure(
            text=i18n.t("scanning" if busy else "overlay_hint", self.lang)
        )

    def on_scan(self) -> None:
        trace = perf.Trace("scan", self.lang)
        with trace.stage("screen_capture"):
            image = self.grab_region()
        if image.width < 8 or image.height < 8:
            self.panel.render_error(ValueError(i18n.t("empty_capture", self.lang)))
            self.panel.show_below(self)
            return

        lang = self.lang
        self.panel.render_busy()
        self.panel.show_below(self)
        run_async(
            self,
            trace.wrap(lambda: self.session.run(image, lang)),
            trace.on_done(self._on_answer),
            trace.on_error(self._on_error),
            busy=self._busy,
        )

    def _on_answer(self, result) -> None:
        self.panel.render(result)
        self.panel.show_below(self)
        if self.on_result:
            self.on_result(result)
        # Drop the image and transcription now that they are on screen: the next
        # scan starts from nothing, so cost per scan stays flat.
        self.session.reset()

    def _on_error(self, exc: Exception) -> None:
        self.panel.render_error(exc)
        self.panel.show_below(self)
        self.session.reset()

    def close(self) -> None:
        self.session.reset()
        self.panel.destroy()
        self.destroy()


def run_standalone() -> None:
    """Overlay without the chat window, for `python -m core.overlay`."""
    enable_dpi_awareness()
    root = tk.Tk()
    root.withdraw()
    ScanOverlay(root)
    root.mainloop()


if __name__ == "__main__":
    run_standalone()
