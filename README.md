# Study chatbot and mock exam

Two separate, independent projects live in this repo:

| Folder | What it is |
|---|---|
| [`chatbot/`](chatbot/) | Local RAG chatbot over your own study notes (DeepSeek + ChromaDB desktop app). See [chatbot/README.md](chatbot/README.md). |
| [`exam/`](exam/) | Self-contained HTML mock exam simulator (up to 100 questions, 2-hour timer, 50% pass), plus a `run.bat` to serve it to other devices on the same Wi-Fi. |

They don't share code or data. `chatbot/` has its own `venv`, `.env` and
`notes/` folder; `exam/` is a single static HTML file with everything embedded.
Pick the subfolder for what you're working on.

## Bring your own material

No textbook or exam content is included. Both apps come with a small original
sample about the water cycle, in Bahasa Malaysia, so you can try them.

- **Chatbot:** put your own `.md` notes in `chatbot/notes/`. Git ignores
  everything in that folder, so your notes are not published by accident.
- **Exam:** replace `QUESTION_BANK` near the top of the script in
  `exam/index.html`. The exam length, timer and pass mark are set just below it.

Only use material you have the right to copy and convert.

## Licence

The code is GPLv3, see [LICENSE](LICENSE). The bundled fonts, Caprasimo and
Figtree, are under the SIL Open Font License 1.1; their licence texts are in
[`chatbot/assets/fonts/`](chatbot/assets/fonts/).
