# Local RAG Chatbot for study notes

Desktop chat over your own Markdown notes, answered by DeepSeek and grounded in
retrieved chunks. The notes folder starts empty; a small sample is included.
A resizable on-screen scan box answers questions without leaving the page they
are on, and the whole UI switches between Bahasa Malaysia and English.

## Setup

0. All commands below assume your terminal's working directory is this
   `chatbot/` folder (`cd chatbot` from the repo root first).
1. Create a Python 3.11 virtual environment and install the dependencies:
   ```
   py -3.11 -m venv venv
   venv\Scripts\activate
   python -m pip install -r requirements.txt
   ```
2. Copy `.env.example` to `.env` and add your DeepSeek key (get one at platform.deepseek.com):
   ```
   DEEPSEEK_API_KEY=sk-...
   ```
3. Put your own `.md` notes in `notes/`. Git ignores that folder's contents. To
   index an Obsidian vault as well, add it as a second root in `.env`:
   ```
   CORPUS_ROOTS=notes=notes;vault=C:\path\to\MyVault
   ```
   To try the app before adding notes, use the sample instead:
   ```
   CORPUS_ROOTS=sample=samples
   ```
   Passages retrieved from your notes are sent to DeepSeek as part of each
   question. Only use material you have the right to copy and convert.

## Run

```
python ingest.py           # build the index (rerun after notes change)
python eval_retrieval.py   # retrieval check on the sample note, passes at >= 80%
python chat_app.py         # the GUI
python -m core.overlay     # just the scan box, no chat window
```

Or just double-click `run.bat` — it checks the venv, the API key and the
index (offering to build it if missing), then starts the GUI. A console window
stays behind the app so a crash leaves its traceback readable.

`ingest.py` rebuilds from scratch each run, which is fine for a few dozen
chapters. With no notes, the app still opens and tells you to add some.

## The scan box

Click **Imbas Skrin / Scan Screen** in the app (or run `python -m core.overlay`).
A red-bordered box floats above every other window:

- drag the **top bar** to move it, drag the **bottom-right corner** to resize
  (minimum 220×140);
- the middle is a real hole — you can read through it and click through it, so
  the page underneath stays scrollable while the box sits on it;
- press **Imbas / Scan**. The answer opens in a panel below the box, with the
  sections it came from and the text the model read off the screen.

Each scan is two API calls: the vision model transcribes what is inside the box,
then that text goes through the normal retrieval path so the answer is grounded
in the notes and cites sections.

Win+Shift+S still works — **Baca Papan Klip / Read Clipboard** answers from
whatever image is on the clipboard. That is the fallback for fullscreen or
protected windows the overlay cannot sit on top of.

## Language

The `MS | EN` toggle switches the interface labels *and* the answer language,
and is remembered in `data/prefs.json` (initial value: `DEFAULT_LANG` in
`.env`). Your notes are not translated: the embedding model is multilingual, so
questions match across languages, and in EN mode the model answers in English
and keeps original technical terms in brackets.

## Cost

Nothing accumulates between questions. Every call rebuilds its prompt from
scratch, no chat history is kept or resent, and `ScanSession.reset()` drops the
image and transcription as soon as the answer is on screen — so the tenth scan
costs the same as the first. Each answer ends with its token count so the bill
is visible rather than guessed. Screenshots are downscaled to
`MAX_IMAGE_EDGE` (1600px) before upload, since image tokens dominate the cost
of a scan.

## Performance logs

Every request is timed stage by stage and written to a folder for the day the
app was started, so different days never mix:

```
logs/
  2026-12-27/
    usage.jsonl       real use, one line per request
    benchmark.jsonl   benchmark runs only
    report.txt        open in Notepad
  report-all.txt      all dates together
```

```
python perf_report.py                    # latest date
python perf_report.py --date 2026-12-27  # one date
python perf_report.py --all              # every date, best for deciding what to change
python perf_report.py --compare TOP_K    # did changing a setting help?
python perf_benchmark.py                 # 20 questions + 5 scans, about 30 PAID API calls
```

- Launches on the same day share a file but have their own run id, and the
  report lists them separately.
- Only timings, sizes, token counts and settings are logged, never question,
  answer or scanned text. Failures log the error type and stage only.
- The report suggests what to change once a path (typed, scan, clipboard,
  startup) has 20 answered requests.
- Startup is timed for `chat_app.py` only, not the standalone scan box.
- `logs/` is gitignored and nothing in it is deleted automatically.
  `PERF_LOG=0` in `.env` turns logging off.

## Tests

```
python -m unittest discover -s tests -t . -v
```

No API calls: every model reply is fake.

## Layout

| File | Role |
|---|---|
| `core/config.py` | `.env` loading, corpus roots |
| `core/prefs.py` | `data/prefs.json` — UI choices that outlive a run |
| `core/i18n.py` | MS/EN interface strings and system prompts |
| `core/chunker.py` | frontmatter/TOC/nav stripping, heading-aware splitting |
| `core/embeddings.py` | multilingual e5 embeddings (`query:`/`passage:` prefixes) |
| `core/vectorstore.py` | ChromaDB persistence |
| `core/llm.py` | DeepSeek text + vision calls, token usage, image downscaling |
| `core/rag.py` | retrieve → prompt → answer |
| `core/scan.py` | screen scan pipeline: transcribe → retrieve → answer |
| `core/overlay.py` | the floating scan box and its result panel |
| `core/perf.py` | times each request and writes `logs/<date>/` |
| `core/threading_util.py` | run blocking calls off the UI thread |
| `eval_retrieval.py` | section hit-rate against a question file |
| `perf_report.py` | turns the logs into a text report with suggestions |
| `perf_benchmark.py` | fixed question set for before/after timing (paid calls) |
| `chat_app.py` | customtkinter GUI |

## Notes on the corpus

- Notes are Markdown files. Headings become the section names shown as sources;
  text before the first heading is filed under the file name.
- Self-test questions in `[!question]` callouts are left out of the index, so
  the app does not quote a question as if it were an answer.
- List contents pages and answer keys in `SKIP_FILES` in `.env` to leave them
  out too.
- `eval_retrieval.py --questions my_questions.json` runs the same check on your
  own notes; `samples/soalan.json` shows the format.
- Model ids: `deepseek-v4-flash`, `deepseek-v4-pro`,
  `deepseek-v4-flash-vision-exp`. The old `deepseek-chat` /
  `deepseek-reasoner` names were retired 2026-07-24.

## Windows specifics

- Run natively on Windows, not in WSL — the overlay needs the real desktop.
- The app sets per-monitor-v2 DPI awareness at startup so Tk coordinates and
  `ImageGrab` pixels agree. Without it the capture is offset on any display not
  at 100% scaling.
