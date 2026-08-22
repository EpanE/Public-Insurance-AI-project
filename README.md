# Public Insurance

Two separate, independent projects live in this repo:

| Folder | What it is |
|---|---|
| [`chatbot/`](chatbot/) | Local RAG chatbot over the insurance pre-contract exam notes (DeepSeek + ChromaDB desktop app). See [chatbot/README.md](chatbot/README.md). |
| [`exam/`](exam/) | Self-contained HTML mock exam simulator (100 questions, 2-hour timer, 50% pass), plus a `run.bat` to serve it to other devices on the same Wi-Fi. See [exam/run.bat](exam/run.bat). |

They don't share code or data — `chatbot/` has its own `venv`, `.env`, and
`md/` notes; `exam/` is a single static HTML file with everything embedded.
Pick the subfolder for what you're working on.
