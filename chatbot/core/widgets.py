"""Chat message bubbles for the Organic-themed chat log.

Each turn is appended as its own set of widgets inside a CTkScrollableFrame,
rather than as text runs in a single textbox — this is what lets the user
turn and the assistant turn look like distinct cards (per the Nota Insurans
design) instead of one continuous log.
"""
from __future__ import annotations

import customtkinter as ctk

from core import i18n, theme

WRAP = 480


def _row(parent: ctk.CTkBaseClass) -> ctk.CTkFrame:
    row = ctk.CTkFrame(parent, fg_color="transparent")
    row.pack(fill="x", pady=(0, 10))
    return row


def add_intro(parent: ctk.CTkBaseClass, text: str) -> ctk.CTkLabel:
    lbl = ctk.CTkLabel(
        parent,
        text=text,
        font=theme.FONT_BODY(12),
        text_color=theme.MUTED,
        justify="left",
        anchor="w",
        wraplength=WRAP + 60,
    )
    lbl.pack(fill="x", pady=(0, 10))
    return lbl


def add_user_turn(parent: ctk.CTkBaseClass, text: str, lang: str) -> None:
    row = _row(parent)
    wrap = ctk.CTkFrame(row, fg_color="transparent")
    wrap.pack(side="right", anchor="e")

    ctk.CTkLabel(
        wrap,
        text=i18n.t("you", lang).upper(),
        font=theme.FONT_BODY(10, "bold"),
        text_color=theme.MUTED,
        anchor="e",
    ).pack(anchor="e", padx=4)

    card = ctk.CTkFrame(wrap, fg_color=theme.BUBBLE_USER, corner_radius=16)
    card.pack(anchor="e")
    ctk.CTkLabel(
        card,
        text=text,
        font=theme.FONT_BODY(13),
        text_color=theme.TEXT,
        justify="left",
        anchor="w",
        wraplength=WRAP,
    ).pack(padx=16, pady=12)


def add_answer_turn(
    parent: ctk.CTkBaseClass,
    text: str,
    sources: list[str],
    tokens: int,
    lang: str,
) -> None:
    row = _row(parent)
    wrap = ctk.CTkFrame(row, fg_color="transparent")
    wrap.pack(side="left", anchor="w")

    card = ctk.CTkFrame(wrap, fg_color=theme.BUBBLE_ANSWER, corner_radius=16)
    card.pack(anchor="w")
    inner = ctk.CTkFrame(card, fg_color="transparent")
    inner.pack(padx=16, pady=12, fill="x")

    ctk.CTkLabel(
        inner,
        text=i18n.t("answer", lang).upper(),
        font=theme.FONT_BODY(10, "bold"),
        text_color=theme.ACCENT_DARK,
        anchor="w",
    ).pack(anchor="w")

    ctk.CTkLabel(
        inner,
        text=text,
        font=theme.FONT_BODY(13),
        text_color=theme.TEXT,
        justify="left",
        anchor="w",
        wraplength=WRAP,
    ).pack(anchor="w", pady=(4, 0))

    if sources:
        ctk.CTkLabel(
            inner,
            text=i18n.t("sources", lang).upper(),
            font=theme.FONT_BODY(10, "bold"),
            text_color=theme.ACCENT_DARK,
            anchor="w",
        ).pack(anchor="w", pady=(10, 4))

        pills = ctk.CTkFrame(inner, fg_color="transparent")
        pills.pack(anchor="w", fill="x")
        for src in sources:
            ctk.CTkLabel(
                pills,
                text=src,
                font=theme.FONT_BODY(11),
                text_color=theme.ACCENT,
                fg_color="transparent",
                corner_radius=999,
                border_width=1,
                border_color=theme.ACCENT,
                wraplength=WRAP,
                justify="left",
            ).pack(anchor="w", pady=2, ipadx=10, ipady=3)

    ctk.CTkLabel(
        inner,
        text=f"{i18n.t('context_reset', lang)} — {tokens:,} {i18n.t('tokens', lang)}",
        font=theme.FONT_BODY(10),
        text_color=theme.MUTED,
        anchor="w",
    ).pack(anchor="w", pady=(10, 0))


def add_error(parent: ctk.CTkBaseClass, text: str) -> None:
    row = _row(parent)
    ctk.CTkLabel(
        row,
        text=text,
        font=theme.FONT_BODY(12),
        text_color=theme.ACCENT,
        justify="left",
        anchor="w",
        wraplength=WRAP + 60,
    ).pack(anchor="w")
