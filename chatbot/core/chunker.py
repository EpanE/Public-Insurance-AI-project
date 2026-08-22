"""Markdown -> chunks, tuned for the Obsidian-flavoured files in md/.

The insurance chapters carry a lot of material that must not reach the index:
YAML frontmatter, a nav line of wikilinks, a `## Kandungan Bab` table of
contents, `<!-- ms. NN -->` page markers, and `> [!question]-` callouts holding
self-assessment MCQs. The MCQs are additionally scrambled by the PDF->md
conversion (option blocks land under the wrong stem), so they are pulled out
separately for use as eval data rather than indexed as knowledge.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

FRONTMATTER_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n", re.DOTALL)
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
WIKILINK_RE = re.compile(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]")
CALLOUT_START_RE = re.compile(r"^>\s*\[!(\w+)\][-+]?\s*(.*)$")
NAV_LINE_RE = re.compile(r"^\[\[.+\]\].*·")
TOC_HEADINGS = {"kandungan bab", "kandungan"}


@dataclass
class Chunk:
    text: str
    source_file: str
    root: str
    heading_path: str
    chunk_index: int
    bab: str | None = None
    bahagian: str | None = None
    muka_surat: str | None = None

    @property
    def id(self) -> str:
        return f"{self.root}:{self.source_file}:{self.chunk_index}"

    def metadata(self) -> dict[str, str]:
        """Chroma rejects None values, so drop empty fields."""
        meta = {
            "source_file": self.source_file,
            "root": self.root,
            "heading_path": self.heading_path,
            "chunk_index": str(self.chunk_index),
            "bab": self.bab,
            "bahagian": self.bahagian,
            "muka_surat": self.muka_surat,
        }
        return {k: v for k, v in meta.items() if v}


@dataclass
class QuestionBlock:
    """A `[!question]` callout, kept out of the index but useful for eval."""
    source_file: str
    bab: str | None
    text: str


def strip_wikilinks(text: str) -> str:
    """`[[Target|Alias]]` -> `Alias`, `[[Target]]` -> `Target`."""
    return WIKILINK_RE.sub(lambda m: m.group(2) or m.group(1), text)


def parse_frontmatter(raw: str) -> tuple[dict, str]:
    match = FRONTMATTER_RE.match(raw)
    if not match:
        return {}, raw
    try:
        meta = yaml.safe_load(match.group(1)) or {}
    except yaml.YAMLError:
        meta = {}
    if not isinstance(meta, dict):
        meta = {}
    return meta, raw[match.end():]


def _heading_path(stack: list[str]) -> str:
    return " > ".join(stack)


def _split_long(text: str, max_chars: int, overlap: int) -> list[str]:
    """Split on paragraph boundaries, carrying `overlap` chars of tail context
    into the next piece so a sentence cut in half still has its lead-in."""
    if len(text) <= max_chars:
        return [text]
    pieces: list[str] = []
    buf = ""
    for para in re.split(r"\n\s*\n", text):
        para = para.strip()
        if not para:
            continue
        if buf and len(buf) + len(para) + 2 > max_chars:
            pieces.append(buf)
            buf = (buf[-overlap:] + "\n\n" + para) if overlap else para
        else:
            buf = f"{buf}\n\n{para}" if buf else para
    if buf:
        pieces.append(buf)
    return pieces


def chunk_markdown(
    path: Path,
    root_label: str,
    *,
    max_chars: int = 1200,
    overlap: int = 150,
    min_chars: int = 80,
) -> tuple[list[Chunk], list[QuestionBlock]]:
    raw = path.read_text(encoding="utf-8")
    meta, body = parse_frontmatter(raw)
    body = HTML_COMMENT_RE.sub("", body)

    bab = str(meta["bab"]) if meta.get("bab") is not None else None
    bahagian = meta.get("bahagian")
    muka_surat = meta.get("muka_surat_buku")

    heading_stack: list[str] = []
    sections: list[tuple[str, list[str]]] = []  # (heading_path, lines)
    questions: list[QuestionBlock] = []
    q_buffer: list[str] = []
    in_question = False
    skip_section = False

    for line in body.splitlines():
        stripped = line.strip()

        if in_question:
            # Callout continues while lines stay quoted or blank.
            if stripped.startswith(">"):
                q_buffer.append(re.sub(r"^>\s?", "", stripped))
                continue
            if not stripped:
                continue
            questions.append(
                QuestionBlock(path.name, bab, strip_wikilinks("\n".join(q_buffer)).strip())
            )
            q_buffer, in_question = [], False

        callout = CALLOUT_START_RE.match(stripped)
        if callout:
            kind = callout.group(1).lower()
            if kind == "question":
                in_question = True
                q_buffer = [callout.group(2)] if callout.group(2) else []
                continue
            # Other callouts (abstract, note, tip) are real content: unquote them.
            if not skip_section and sections and callout.group(2):
                sections[-1][1].append(strip_wikilinks(callout.group(2)))
            continue

        heading = HEADING_RE.match(line)
        if heading:
            level, title = len(heading.group(1)), strip_wikilinks(heading.group(2))
            heading_stack = heading_stack[: level - 1]
            while len(heading_stack) < level - 1:
                heading_stack.append("")
            heading_stack.append(title)
            skip_section = title.strip().lower() in TOC_HEADINGS
            if not skip_section:
                sections.append((_heading_path([h for h in heading_stack if h]), []))
            continue

        if skip_section or NAV_LINE_RE.match(stripped):
            continue
        if not sections:
            continue
        text = re.sub(r"^>\s?", "", stripped) if stripped.startswith(">") else stripped
        sections[-1][1].append(strip_wikilinks(text))

    if in_question and q_buffer:
        questions.append(
            QuestionBlock(path.name, bab, strip_wikilinks("\n".join(q_buffer)).strip())
        )

    chunks: list[Chunk] = []
    for heading_path, lines in sections:
        body_text = "\n".join(lines).strip()
        body_text = re.sub(r"\n{3,}", "\n\n", body_text)
        if len(body_text) < min_chars:
            # A bare heading with no prose of its own; its children carry the text.
            continue
        for piece in _split_long(body_text, max_chars, overlap):
            chunks.append(
                Chunk(
                    # The heading path rides along in the embedded text so the
                    # vector reflects which chapter/section the prose came from.
                    text=f"{heading_path}\n\n{piece}",
                    source_file=path.name,
                    root=root_label,
                    heading_path=heading_path,
                    chunk_index=len(chunks),
                    bab=bab,
                    bahagian=bahagian,
                    muka_surat=muka_surat,
                )
            )
    return chunks, questions
