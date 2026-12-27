"""Desktop chat window over the note index, plus screen scanning.

Threading note: tkinter is not thread-safe. API calls run on a worker thread and
hand their result back to the UI thread via `widget.after(0, ...)` — see
`core.threading_util`. Widgets are never touched from the worker.

Cost note: every call made from here is stateless. No chat history is kept or
resent, so the tenth question costs the same as the first.
"""
from __future__ import annotations

import time

_T0 = time.perf_counter()  # before the slow imports, so startup time includes them

import ctypes
import sys
import tkinter as tk

import customtkinter as ctk
from PIL import Image, ImageGrab

from core import i18n, llm, perf, prefs, rag, theme, widgets
from core.overlay import ScanOverlay, enable_dpi_awareness
from core.threading_util import run_async

_IMPORTS_MS = (time.perf_counter() - _T0) * 1000

enable_dpi_awareness()
theme.load_fonts()
ctk.set_appearance_mode("light")
ctk.set_default_color_theme("blue")

TITLEBAR_H = 34
GRIP = 16
MIN_W, MIN_H = 640, 480

GWL_EXSTYLE = -20
WS_EX_APPWINDOW = 0x00040000
WS_EX_TOOLWINDOW = 0x00000080


class ChatApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        self.lang = prefs.get("lang")
        self.overlay: ScanOverlay | None = None

        self.title(i18n.t("title", self.lang))
        self.geometry("900x680")
        self.configure(fg_color=theme.BG)
        self.minsize(MIN_W, MIN_H)
        self.overrideredirect(True)
        self.grid_rowconfigure(3, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # ---- borderless-window chrome: drag bar + close + resize grip ----
        titlebar = ctk.CTkFrame(self, fg_color=theme.BG, height=TITLEBAR_H, corner_radius=0)
        titlebar.grid(row=0, column=0, columnspan=3, sticky="ew")
        titlebar.grid_propagate(False)

        close_btn = ctk.CTkButton(
            titlebar,
            text="✕",
            width=34,
            height=TITLEBAR_H,
            corner_radius=0,
            fg_color="transparent",
            hover_color=theme.ACCENT,
            text_color=theme.TEXT,
            font=theme.FONT_BODY(13),
            command=self.destroy,
        )
        close_btn.pack(side="right")

        for w in (titlebar,):
            w.bind("<Button-1>", self._start_move)
            w.bind("<B1-Motion>", self._on_move)

        self.grip = ctk.CTkLabel(
            self, text="", fg_color="transparent", width=GRIP, height=GRIP, cursor="size_nw_se"
        )
        self.grip.place(relx=1.0, rely=1.0, anchor="se")
        self.grip.bind("<Button-1>", self._start_resize)
        self.grip.bind("<B1-Motion>", self._on_resize)

        self.after(10, self._ensure_taskbar_icon)

        # ---- card header: app name + subtitle, lang switch, overlay button ----
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=1, column=0, columnspan=3, padx=16, pady=(16, 0), sticky="ew")

        title_col = ctk.CTkFrame(header, fg_color="transparent")
        title_col.pack(side="left", anchor="w")
        self.app_name_lbl = ctk.CTkLabel(
            title_col,
            text=i18n.t("app_name", self.lang),
            font=theme.FONT_DISPLAY(22),
            text_color=theme.TEXT,
            anchor="w",
        )
        self.app_name_lbl.pack(anchor="w")
        self.subtitle_lbl = ctk.CTkLabel(
            title_col,
            text=i18n.t("subtitle", self.lang),
            font=theme.FONT_BODY(12),
            text_color=theme.MUTED,
            anchor="w",
        )
        self.subtitle_lbl.pack(anchor="w")

        controls = ctk.CTkFrame(header, fg_color="transparent")
        controls.pack(side="right", anchor="e")

        self.lang_switch = ctk.CTkSegmentedButton(
            controls,
            values=["MS", "EN"],
            width=110,
            corner_radius=999,
            fg_color=theme.PILL_INACTIVE,
            unselected_color=theme.PILL_INACTIVE,
            unselected_hover_color=theme.PILL_INACTIVE,
            selected_color=theme.ACCENT,
            selected_hover_color=theme.ACCENT_DARK,
            text_color=theme.BUBBLE_ANSWER,
            text_color_disabled=theme.BUBBLE_ANSWER,
            font=theme.FONT_BODY(12, "bold"),
            command=lambda value: self.set_lang(value.lower()),
        )
        self.lang_switch.set(self.lang.upper())
        self.lang_switch.pack(side="left", padx=(0, 8))

        self.overlay_btn = ctk.CTkButton(
            controls,
            text="⚙ " + i18n.t("overlay", self.lang),
            width=150,
            corner_radius=999,
            fg_color=theme.BG,
            hover_color=theme.CARD,
            text_color=theme.TEXT,
            border_width=1,
            border_color=theme.TEXT,
            font=theme.FONT_DISPLAY(12),
            command=self.open_overlay,
        )
        self.overlay_btn.pack(side="left")

        # ---- chat card ----
        card = ctk.CTkFrame(self, fg_color=theme.CARD, corner_radius=20)
        card.grid(row=2, column=0, rowspan=2, columnspan=3, padx=16, pady=16, sticky="nsew")
        card.grid_rowconfigure(0, weight=1)
        card.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        self.chat = ctk.CTkScrollableFrame(card, fg_color="transparent")
        self.chat.grid(row=0, column=0, columnspan=3, padx=16, pady=16, sticky="nsew")

        self.entry = ctk.CTkEntry(
            card,
            placeholder_text=i18n.t("ask_placeholder", self.lang),
            corner_radius=999,
            fg_color=theme.BUBBLE_ANSWER,
            border_color=theme.BORDER,
            text_color=theme.TEXT,
            font=theme.FONT_BODY(13),
            height=40,
        )
        self.entry.grid(row=1, column=0, padx=(16, 6), pady=(0, 16), sticky="ew")
        self.entry.bind("<Return>", lambda _e: self.on_send())
        card.grid_columnconfigure(0, weight=1)

        self.send_btn = ctk.CTkButton(
            card,
            text=i18n.t("send", self.lang) + " →",
            width=100,
            height=40,
            corner_radius=999,
            fg_color=theme.ACCENT,
            hover_color=theme.ACCENT_DARK,
            text_color=theme.BUBBLE_ANSWER,
            font=theme.FONT_DISPLAY(13),
            command=self.on_send,
        )
        self.send_btn.grid(row=1, column=1, padx=6, pady=(0, 16))

        self.shot_btn = ctk.CTkButton(
            card,
            text="\U0001F4CB " + i18n.t("clipboard", self.lang),
            width=160,
            height=40,
            corner_radius=999,
            fg_color=theme.BG,
            hover_color=theme.BUBBLE_ANSWER,
            text_color=theme.TEXT,
            border_width=1,
            border_color=theme.TEXT,
            font=theme.FONT_DISPLAY(12),
            command=self.on_screenshot,
        )
        self.shot_btn.grid(row=1, column=2, padx=(6, 16), pady=(0, 16))

        self._busy_lbl: ctk.CTkLabel | None = None
        self.intro_lbl = widgets.add_intro(self.chat, i18n.t("ready", self.lang))

    # ---------- borderless-window chrome ----------

    def _ensure_taskbar_icon(self) -> None:
        """`overrideredirect` windows are normally invisible to the Windows
        taskbar/Alt-Tab; force the WS_EX_APPWINDOW style back on so this one
        still shows up. The withdraw/deiconify round-trip is required for
        Windows to actually pick up the changed style."""
        if sys.platform != "win32":
            return
        try:
            hwnd = ctypes.windll.user32.GetParent(self.winfo_id())
            style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            style = (style & ~WS_EX_TOOLWINDOW) | WS_EX_APPWINDOW
            ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
            self.withdraw()
            self.after(10, self.deiconify)
        except (AttributeError, OSError):
            pass

    def _start_move(self, event: tk.Event) -> None:
        self._move_dx = event.x_root - self.winfo_rootx()
        self._move_dy = event.y_root - self.winfo_rooty()

    def _on_move(self, event: tk.Event) -> None:
        self.geometry(f"+{event.x_root - self._move_dx}+{event.y_root - self._move_dy}")

    def _start_resize(self, event: tk.Event) -> None:
        self._resize_w, self._resize_h = self.winfo_width(), self.winfo_height()
        self._resize_x, self._resize_y = event.x_root, event.y_root

    def _on_resize(self, event: tk.Event) -> None:
        w = max(MIN_W, self._resize_w + event.x_root - self._resize_x)
        h = max(MIN_H, self._resize_h + event.y_root - self._resize_y)
        self.geometry(f"{w}x{h}")

    # ---------- UI helpers (main thread only) ----------

    def _t(self, key: str) -> str:
        return i18n.t(key, self.lang)

    def _scroll_to_bottom(self) -> None:
        self.chat.update_idletasks()
        self.chat._parent_canvas.yview_moveto(1.0)

    def _show_busy(self, text: str) -> None:
        self._busy_lbl = ctk.CTkLabel(
            self.chat,
            text=text,
            font=theme.FONT_BODY(12),
            text_color=theme.MUTED,
            anchor="w",
        )
        self._busy_lbl.pack(anchor="w", pady=(0, 10))
        self._scroll_to_bottom()

    def _clear_busy(self) -> None:
        if self._busy_lbl is not None:
            self._busy_lbl.destroy()
            self._busy_lbl = None

    def _busy(self, busy: bool) -> None:
        state = "disabled" if busy else "normal"
        self.send_btn.configure(state=state)
        self.shot_btn.configure(state=state)

    def _error(self, exc: Exception) -> None:
        self._clear_busy()
        widgets.add_error(self.chat, f"[{self._t('error')}] {type(exc).__name__}: {exc}")
        self._scroll_to_bottom()

    def _run(self, trace: perf.Trace, work, on_done) -> None:
        run_async(
            self,
            trace.wrap(work),
            trace.on_done(on_done),
            trace.on_error(self._error),
            busy=self._busy,
        )

    # ---------- language ----------

    def set_lang(self, lang: str) -> None:
        """Retranslates static chrome in place; past chat bubbles keep
        whatever language they were answered in."""
        self.lang = lang
        prefs.save(lang=lang)
        self.title(self._t("title"))
        self.app_name_lbl.configure(text=self._t("app_name"))
        self.subtitle_lbl.configure(text=self._t("subtitle"))
        self.lang_switch.set(lang.upper())
        self.overlay_btn.configure(text="⚙ " + self._t("overlay"))
        self.send_btn.configure(text=self._t("send") + " →")
        self.shot_btn.configure(text="\U0001F4CB " + self._t("clipboard"))
        self.entry.configure(placeholder_text=self._t("ask_placeholder"))
        if self.overlay is not None and self.overlay.winfo_exists():
            self.overlay.set_lang(lang)

    # ---------- actions ----------

    def open_overlay(self) -> None:
        """One overlay at a time — a second one would just fight the first for
        the topmost slot."""
        if self.overlay is not None and self.overlay.winfo_exists():
            self.overlay.deiconify()
            self.overlay.lift()
            return
        self.overlay = ScanOverlay(self, lang=self.lang, on_lang_change=self.set_lang)

    def on_send(self) -> None:
        question = self.entry.get().strip()
        if not question:
            return
        lang = self.lang
        trace = perf.Trace("typed", lang)
        self.entry.delete(0, tk.END)
        widgets.add_user_turn(self.chat, question, lang)
        self._show_busy(self._t("searching"))
        self._run(
            trace,
            lambda: rag.answer(question, lang=lang),
            lambda ans: self._on_answer(ans),
        )

    def _on_answer(self, ans) -> None:
        self._clear_busy()
        widgets.add_answer_turn(self.chat, ans.text, ans.sources, ans.tokens, self.lang)
        self._scroll_to_bottom()

    def on_screenshot(self) -> None:
        """Fallback path for anything the overlay cannot sit on top of.

        Reads whatever Win+Shift+S left on the clipboard. grabclipboard()
        returns an Image, a list of file paths, or None — all three happen."""
        started = time.perf_counter()
        grabbed = ImageGrab.grabclipboard()
        if isinstance(grabbed, list):
            paths = [p for p in grabbed if p.lower().endswith((".png", ".jpg", ".jpeg", ".bmp"))]
            if not paths:
                widgets.add_error(self.chat, f"[{self._t('error')}] {self._t('clipboard_not_image')}")
                self._scroll_to_bottom()
                return
            image = Image.open(paths[0])
        elif isinstance(grabbed, Image.Image):
            image = grabbed
        else:
            widgets.add_error(self.chat, f"[{self._t('error')}] {self._t('no_clipboard_image')}")
            self._scroll_to_bottom()
            return

        lang = self.lang
        trace = perf.Trace("clipboard", lang, started=started)
        question = self.entry.get().strip() or i18n.transcribe_prompt(lang)
        trace.fields["question_chars"] = len(question)
        self.entry.delete(0, tk.END)
        widgets.add_user_turn(self.chat, f"{self._t('you_image')}: {question}", lang)
        self._show_busy(self._t("sending_image"))
        # Straight to the vision model: no vector store, nothing persisted.
        self._run(
            trace,
            lambda: llm.ask_about_image(image, question),
            lambda reply: self._on_image_reply(reply),
        )

    def _on_image_reply(self, reply) -> None:
        self._clear_busy()
        widgets.add_answer_turn(self.chat, reply.text, [], reply.tokens, self.lang)
        self._scroll_to_bottom()


if __name__ == "__main__":
    startup = perf.Trace("startup", started=_T0)
    startup.add_ms("imports", _IMPORTS_MS)
    with startup.stage("window"):
        app = ChatApp()
    startup.lang = app.lang
    app.after_idle(startup.finish)
    app.mainloop()
