"""Desktop chat window over the note index, plus screen scanning.

Threading note: tkinter is not thread-safe. API calls run on a worker thread and
hand their result back to the UI thread via `widget.after(0, ...)` — see
`core.threading_util`. Widgets are never touched from the worker.

Cost note: every call made from here is stateless. No chat history is kept or
resent, so the tenth question costs the same as the first.
"""
from __future__ import annotations

import tkinter as tk

import customtkinter as ctk
from PIL import Image, ImageGrab

from core import i18n, llm, prefs, rag
from core.overlay import ScanOverlay, enable_dpi_awareness
from core.threading_util import run_async

enable_dpi_awareness()
ctk.set_appearance_mode("system")
ctk.set_default_color_theme("blue")


class ChatApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        self.lang = prefs.get("lang")
        self.overlay: ScanOverlay | None = None

        self.title(i18n.t("title", self.lang))
        self.geometry("900x680")
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # ---- header: language + overlay ----
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, columnspan=3, padx=12, pady=(12, 0), sticky="ew")

        self.lang_switch = ctk.CTkSegmentedButton(
            header,
            values=["MS", "EN"],
            width=120,
            command=lambda value: self.set_lang(value.lower()),
        )
        self.lang_switch.set(self.lang.upper())
        self.lang_switch.pack(side="left")

        self.overlay_btn = ctk.CTkButton(
            header, text=i18n.t("overlay", self.lang), width=150, command=self.open_overlay
        )
        self.overlay_btn.pack(side="right")

        # ---- chat log ----
        self.log = ctk.CTkTextbox(self, wrap="word", font=("Segoe UI", 13))
        self.log.grid(row=1, column=0, columnspan=3, padx=12, pady=(8, 6), sticky="nsew")
        self.log.configure(state="disabled")

        self.entry = ctk.CTkEntry(self, placeholder_text=i18n.t("ask_placeholder", self.lang))
        self.entry.grid(row=2, column=0, padx=(12, 6), pady=(0, 12), sticky="ew")
        self.entry.bind("<Return>", lambda _e: self.on_send())

        self.send_btn = ctk.CTkButton(
            self, text=i18n.t("send", self.lang), width=90, command=self.on_send
        )
        self.send_btn.grid(row=2, column=1, padx=6, pady=(0, 12))

        self.shot_btn = ctk.CTkButton(
            self, text=i18n.t("clipboard", self.lang), width=150, command=self.on_screenshot
        )
        self.shot_btn.grid(row=2, column=2, padx=(6, 12), pady=(0, 12))

        self._append(i18n.t("ready", self.lang))

    # ---------- UI helpers (main thread only) ----------

    def _t(self, key: str) -> str:
        return i18n.t(key, self.lang)

    def _append(self, text: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", text)
        self.log.see("end")
        self.log.configure(state="disabled")

    def _busy(self, busy: bool) -> None:
        state = "disabled" if busy else "normal"
        self.send_btn.configure(state=state)
        self.shot_btn.configure(state=state)

    def _error(self, exc: Exception) -> None:
        self._append(f"\n[{self._t('error')}] {type(exc).__name__}: {exc}\n")

    def _run(self, work, on_done) -> None:
        run_async(self, work, on_done, self._error, busy=self._busy)

    def _meter(self, tokens: int) -> str:
        return f"\n[{self._t('context_reset')} - {tokens:,} {self._t('tokens')}]\n"

    # ---------- language ----------

    def set_lang(self, lang: str) -> None:
        """Retranslates in place; the chat log keeps whatever was already said."""
        self.lang = lang
        prefs.save(lang=lang)
        self.title(self._t("title"))
        self.lang_switch.set(lang.upper())
        self.overlay_btn.configure(text=self._t("overlay"))
        self.send_btn.configure(text=self._t("send"))
        self.shot_btn.configure(text=self._t("clipboard"))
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
        self.entry.delete(0, tk.END)
        lang = self.lang
        self._append(f"\n{self._t('you')}: {question}\n\n{self._t('searching')}\n")
        self._run(
            lambda: rag.answer(question, lang=lang),
            lambda ans: self._append(
                f"\n{self._t('answer')}: {ans.text}\n\n{self._t('sources')}:\n"
                + "".join(f"  - {s}\n" for s in ans.sources)
                + self._meter(ans.tokens)
            ),
        )

    def on_screenshot(self) -> None:
        """Fallback path for anything the overlay cannot sit on top of.

        Reads whatever Win+Shift+S left on the clipboard. grabclipboard()
        returns an Image, a list of file paths, or None — all three happen."""
        grabbed = ImageGrab.grabclipboard()
        if isinstance(grabbed, list):
            paths = [p for p in grabbed if p.lower().endswith((".png", ".jpg", ".jpeg", ".bmp"))]
            if not paths:
                self._append(f"\n[{self._t('error')}] {self._t('clipboard_not_image')}\n")
                return
            image = Image.open(paths[0])
        elif isinstance(grabbed, Image.Image):
            image = grabbed
        else:
            self._append(f"\n[{self._t('error')}] {self._t('no_clipboard_image')}\n")
            return

        lang = self.lang
        question = self.entry.get().strip() or i18n.transcribe_prompt(lang)
        self.entry.delete(0, tk.END)
        self._append(f"\n{self._t('you_image')}: {question}\n\n{self._t('sending_image')}\n")
        # Straight to the vision model: no vector store, nothing persisted.
        self._run(
            lambda: llm.ask_about_image(image, question),
            lambda reply: self._append(
                f"\n{self._t('answer')}: {reply.text}\n" + self._meter(reply.tokens)
            ),
        )


if __name__ == "__main__":
    ChatApp().mainloop()
