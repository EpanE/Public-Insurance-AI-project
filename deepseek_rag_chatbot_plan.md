# Local RAG Chatbot with DeepSeek — Project Plan & Status

A desktop chat app that answers questions from the Malaysian insurance
pre-contract exam notes in `md/` (RAG = Retrieval-Augmented Generation),
powered by the DeepSeek API, plus a floating scan box that answers questions
straight off the screen.

Last updated: 2026-08-22.

---

## 0. Status at a glance

| # | Phase | Status |
|---|---|---|
| 0 | Environment setup | **Done** |
| 1 | DeepSeek connectivity | **Done** |
| 2 | Ingest the notes | **Done** |
| 3 | Retrieval + LLM wired together | **Done** |
| 4 | Desktop GUI | **Done** |
| 5 | Screenshot Q&A | **Done** — via vision model, not the OCR originally planned |
| 6 | Polish | **Partly** — threading done; streaming, history save, incremental ingest, pro-model toggle not done |
| 7 | Live scan overlay | **Done** |
| 8 | EN / BM language toggle | **Done** |
| 9 | Bounded context per scan | **Done** |

### Not done, and why

| Item | Why it is still open |
|---|---|
| Streaming responses | Answers arrive fast enough at this length; would complicate the worker/queue path in `core/threading_util.py` |
| Save/reload chat history | Deliberately dropped — it fights Phase 9. Persisted history is the usual way these apps start resending an ever-growing prompt |
| Incremental re-ingestion | `ingest.py` rebuilds the whole index each run; at 34 chapters that takes under a minute, so hashing files to skip unchanged ones has not paid for itself yet |
| `deepseek-v4-pro` toggle | Flash answers the exam questions well; the model id is already a config knob (`LLM_MODEL`), so this is a UI affordance, not new plumbing |
| Clickable source files | Sources are shown as heading paths, not links |
| Global hotkey for Scan | The overlay button is one click; a system-wide hotkey would need a new dependency (`keyboard` / `pynput`) |
| Retrieval misses | `eval_retrieval.py` sits at 27/30 = 90%. Chapters 18, 20 and 29 each miss one question — acceptable against the ≥80% gate, but chunking for those three is the place to look if answers feel off |

---

## 1. The big picture

| Piece | What it does | Tool |
|---|---|---|
| Vector database | Stores the notes as searchable "meaning fingerprints" | ChromaDB (local, free) |
| Embedding model | Turns text into those fingerprints | sentence-transformers, multilingual e5 (local, free) |
| LLM | Writes the actual answers | DeepSeek API (cloud, cheap) |
| Vision | Reads text off a screen region | DeepSeek vision model (cloud) |
| GUI | The chat window | CustomTkinter (local, free) |
| Overlay | The floating scan box | plain tkinter + Pillow `ImageGrab` |

**Only one thing ever leaves the laptop:** the prompt — your question, the note
snippets ChromaDB retrieved, and (when scanning) the image of the box's
interior. Embedding and storage run entirely on the machine.

> Note: this replaced the original Tesseract OCR plan. The vision model reads
> Bahasa Malaysia exam layouts — multi-column stems, lettered options — far more
> reliably than Tesseract did, and it removes a system-level install.

### How it connects

```
md/ chapters (+ optional Obsidian vault)
        │
        ▼  run once, re-run when notes change
   ingest.py → chunk → embed (local) → ChromaDB (local, on disk)
                                              │
Chat window (chat_app.py)                     │
   │                                          │
   ├─ Type a question ─► embed ─► search ─────► top chunks
   │                                              │
   │                          build prompt (question + chunks + MS/EN system)
   │                                              ▼
   │                                    DeepSeek (deepseek-v4-flash)
   ◄──────────── answer + sources + token count ──┘
   │
   ├─ "Imbas Skrin" ─► floating scan box (core/overlay.py)
   │                        │  drag to move, corner to resize, press Scan
   │                        ▼
   │              ImageGrab of the box interior (downscaled to 1600px)
   │                        │
   │                        ▼
   │              vision model transcribes the text only
   │                        │
   │                        └─► same retrieval path as above ─► answer panel
   │                                    then ScanSession.reset()
   │
   └─ "Baca Papan Klip" ─► Win+Shift+S image ─► vision model (fallback path)
```

---

## 2. Project structure (as built)

```
00 Public Insurance/
├── venv/                     # Windows-native virtual environment
├── md/                       # 34 chapters + TOC + answer key
├── data/
│   ├── chroma_db/            # ChromaDB storage
│   └── prefs.json            # UI language choice
├── .env                      # DEEPSEEK_API_KEY, CORPUS_ROOTS, overrides
├── requirements.txt
├── ingest.py                 # build the index
├── eval_retrieval.py         # retrieval gate, >= 80%
├── chat_app.py               # GUI entry point
└── core/
    ├── config.py             # .env loading
    ├── prefs.py              # data/prefs.json
    ├── i18n.py               # MS/EN strings + system prompts
    ├── chunker.py            # heading-aware splitting
    ├── embeddings.py         # multilingual e5
    ├── vectorstore.py        # ChromaDB helpers
    ├── llm.py                # DeepSeek text + vision, usage, image downscale
    ├── rag.py                # retrieve → prompt → answer
    ├── scan.py               # transcribe → retrieve → answer
    ├── overlay.py            # the floating scan box + result panel
    └── threading_util.py     # off-thread calls, results back on the UI thread
```

---

## 3. Phases 0–6 — what was built

**Phase 0 — Environment.** Python 3.11 native on Windows, `venv`,
`requirements.txt`. No Tesseract install needed after the switch to vision.

**Phase 1 — Connectivity.** `core/llm.py` talks to `https://api.deepseek.com`
through the `openai` package. The throwaway `test_deepseek.py` was not kept.

**Phase 2 — Ingest.** `ingest.py` + `core/chunker.py` walk each corpus root,
strip frontmatter/TOC/nav, split on headings, and store chunks with
`heading_path` metadata. `00 - Kandungan.md` and `31 - Jawapan.md` are skipped.
Self-assessment MCQs are excluded from the index (the PDF conversion interleaved
their option blocks under the wrong stems) and reused as eval data.

**Phase 3 — Retrieval + LLM.** `core/rag.py`: embed → query top-k → build a
"answer only from these excerpts" prompt → call DeepSeek → return text plus
distinct source labels. `eval_retrieval.py` checks the retrieved chapter against
the chapter each self-assessment question came from; the gate is 80%, current
score 90%.

**Phase 4 — GUI.** `chat_app.py` in customtkinter: scrollable log, entry box,
Send. API calls run off-thread.

**Phase 5 — Screenshot Q&A.** Win+Shift+S → clipboard → vision model, no vector
store involved. Still present as the fallback for windows the overlay cannot
cover.

**Phase 6 — Polish.** Threading done (see `core/threading_util.py`); the rest
listed as open above.

---

## 4. Phase 7 — Live scan overlay  ✅

The problem: snip, alt-tab, click, read was four actions per question.

`core/overlay.py` puts a red-bordered box above every window:

- `overrideredirect(True)` + `-topmost`, so no title bar and always in front;
- the interior is painted `#010203` and registered as the window's
  `-transparentcolor`, which Windows renders as a genuine hole — readable and
  click-through, so the page underneath stays usable;
- the top bar is the drag handle and carries **Scan**, the `MS|EN` toggle and
  close; a 16px corner grip resizes, clamped to 220×140;
- **capture**: the rectangle is the interior frame's own
  `winfo_rootx/rooty/width/height`. The overlay withdraws itself, waits ~120ms
  for the compositor to repaint, then `ImageGrab.grab(bbox=..., all_screens=True)`.
  Hiding first is what keeps the border and bar out of the image;
- **DPI**: `SetProcessDpiAwareness(2)` runs before any window exists. `ImageGrab`
  returns physical pixels; without awareness Tk reports logical ones and the
  captured region is offset and shrunk on any scaled display;
- the answer opens in a second borderless topmost panel positioned under the
  box (flipped above it near the screen bottom), showing the answer, its source
  chapters, the transcribed text, and the token count.

`python -m core.overlay` runs the box on its own, without the chat window.

**Verified:** capture rectangle equals the hole exactly, with no overlay chrome
in the pixels; resize clamps at the minimum and grows correctly; drag-move lands
on the requested coordinates; the full scan → panel flow renders answer,
sources and transcription.

## 5. Phase 8 — EN / BM  ✅

`core/i18n.py` holds 25 interface strings per language plus the system and
transcription prompts; `core/prefs.py` remembers the choice in
`data/prefs.json` (initial value from `DEFAULT_LANG`).

The toggle appears in both the chat header and the overlay bar, and the two stay
in sync. Switching retranslates the live widgets — no restart.

Retrieval is untouched by the setting: the e5 embedding model is multilingual,
so an English question still matches the Malay passages. In EN mode the system
prompt tells the model the notes are in Bahasa Malaysia, to answer in English,
and to keep each Malay technical term in brackets on first use.

**Verified:** labels retranslate in place, the choice survives a restart, and
`lang` reaches the model call rather than only the UI.

## 6. Phase 9 — Bounded context per scan  ✅

The goal: scan #10 must cost what scan #1 cost.

- **No history exists.** `llm.complete` and `llm.ask_about_image` build their
  message list from scratch on every call. Nothing in the app keeps a
  conversation, and Phase 6's "save chat history" was dropped rather than
  quietly reintroduce one.
- **One slot, cleared on render.** `ScanSession` in `core/scan.py` holds at most
  one `ScanResult`; `reset()` runs the moment the answer is on screen, dropping
  the `PIL.Image` and the transcription.
- **The image is shrunk first.** `llm._prepare` downscales to
  `MAX_IMAGE_EDGE` (1600) and encodes JPEG q85. Image tokens dominate a scan;
  a 2560-wide grab costs several times a 1600-wide one and reads no better for
  typed text.
- **The vision call only transcribes.** Reasoning happens in the cheap text
  call, so the expensive image call produces few output tokens.
- **The count is visible.** `llm.Reply` carries `prompt_tokens` /
  `completion_tokens`; every answer ends with `konteks direset — N token`.

**Verified:** live call returns real usage figures; the session slot is empty
after each render.

---

## 7. Run book

```
venv\Scripts\activate
python ingest.py           # after notes change
python eval_retrieval.py   # must stay >= 80%
python chat_app.py         # chat + overlay
python -m core.overlay     # overlay alone
```

## 8. Things to watch out for

- **Model names**: `deepseek-v4-flash` / `deepseek-v4-pro` /
  `deepseek-v4-flash-vision-exp`. The retired `deepseek-chat` /
  `deepseek-reasoner` names (dropped 2026-07-24) will fail.
- **API key**: stays in `.env`, which is gitignored.
- **Privacy**: retrieved chunks and the scanned image are sent to DeepSeek.
  `md/` is published textbook material; a personal vault added via
  `CORPUS_ROOTS` is not.
- **Windows only, natively**: the overlay needs the real desktop. WSL is the
  wrong place for it.
- **Overlay vs. protected windows**: some fullscreen or DRM-protected surfaces
  capture as black. The clipboard button is the fallback.
- **Display scaling**: the DPI call must stay ahead of window creation. If
  captures ever come back offset, that ordering is the first thing to check.
- **Costs**: DeepSeek has adjusted rates several times in 2026 — check
  `api-docs.deepseek.com/quick_start/pricing` before scaling up usage.

---

## 9. Next, if it comes up

1. Chunking pass on chapters 18, 20 and 29 to close the three eval misses.
2. Global hotkey for Scan, so the overlay never needs a click.
3. Multi-question mode: scan a whole page, answer each MCQ in one pass.
4. `deepseek-v4-pro` toggle on the overlay bar for questions Flash gets wrong.
