# Voice Overlay prototype

Shows the interaction: push-to-talk, editable transcript, spoken summary, approval card,
policy denial, audit log. **The agent is scripted. It runs no commands and edits no files.** It makes no
outbound network calls.

## Run on a Mac
    python3 server.py
Open http://127.0.0.1:8765 in Safari, then File > Add to Dock. (Chrome: install the page as an app.)
Keep `server.py` running while you use it, and reload the app after restarting the server.

## Voice input (optional, once)
    brew install whisper-cpp
    mkdir -p models
    curl -L -o models/ggml-base.en.bin https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base.en.bin
Restart the server. Without this you can type requests and still hear replies.

## Demo script
1. "Why is consumer lag up?"  read-only steps run alone
2. "Fix it"                   approval card with a diff (Cmd+Enter approves, Esc rejects)
3. "Push it"                  denied by policy
4. Open `audit.jsonl`

## Not the real thing yet
- The real build swaps `ask()` for an Agent SDK session and `policy()` for managed settings and the sandbox.
  Python is used here so the demo needs no packages.
- `policy()` matches strings for illustration only. It is not a security boundary.
- Audio goes to a temporary file that is deleted straight after transcription.

## Test
    python3 -m unittest discover tests
