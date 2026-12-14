#!/usr/bin/env python3
"""Voice overlay prototype. Standard library only. The agent is SIMULATED: it runs no tools.

Run:  python3 server.py            then open http://127.0.0.1:8765
Voice input needs whisper.cpp (see README.md). Without it, type the request.
"""
import json
import os
import secrets
import shutil
import subprocess
import tempfile
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PORT = int(os.environ.get("PORT", "8765"))
TOKEN = secrets.token_urlsafe(32)
AUDIT = Path(os.environ.get("AUDIT_LOG", ROOT / "audit.jsonl"))
WHISPER = shutil.which(os.environ.get("WHISPER_BIN", "whisper-cli"))
MODEL = os.environ.get("WHISPER_MODEL", str(ROOT / "models" / "ggml-base.en.bin"))
VOCAB = "Kafka, consumer lag, partition, topic, rebalance, schema registry, offset, payments, runbook, dbt, lineage."
MAX_BODY = 5_000_000        # about 2.5 minutes of 16 kHz mono audio
APPROVAL_TTL = 300
PENDING = {}                # id -> pending approval, single use


def audit(event, **detail):
    with AUDIT.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "event": event, **detail}) + "\n")


def policy(tool, target):
    """Three tiers: allow, ask, deny. Anything unknown is denied."""
    if tool in ("Read", "Grep"):
        return "deny" if ".env" in target or "secret" in target.lower() else "allow"
    if tool == "Bash" and any(w in target for w in ("git push", "deploy", "kubectl apply", "curl ", "rm -rf")):
        return "deny"
    if tool in ("Edit", "Write", "Bash"):
        return "ask"
    return "deny"


def step(tool, target):
    verdict = policy(tool, target)
    audit("tool_call", tool=tool, target=target, decision=verdict, simulated=True)
    return {"tool": tool, "target": target, "decision": verdict}


def ask(text):
    audit("request", transcript=text)
    PENDING.clear()         # a new request withdraws any unanswered card
    low = text.lower()
    if any(w in low for w in ("push", "deploy", "release", "ship")):
        return {"steps": [step("Bash", "git push origin main")],
                "result": "Blocked by policy. Push and deploy are outside this tool.",
                "speech": "I can't push or deploy. That is blocked by policy."}
    if any(w in low for w in ("fix", "change", "increase", "update", "edit", "add")):
        steps = [step("Read", "consumer/config.yaml")]
        diff = ("--- consumer/config.yaml\n+++ consumer/config.yaml\n@@ -3,3 +3,3 @@\n"
                " group.id: payments-enricher\n-max.poll.records: 500\n+max.poll.records: 200\n"
                " session.timeout.ms: 45000")
        steps.append(step("Edit", "consumer/config.yaml"))
        card_id = uuid.uuid4().hex
        PENDING[card_id] = {"tool": "Edit", "target": "consumer/config.yaml", "created": time.time()}
        return {"steps": steps, "result": "Waiting for your decision.", "speech": "Approval needed.",
                "approval": {"id": card_id, "tool": "Edit", "target": "consumer/config.yaml", "detail": diff}}
    if any(w in low for w in ("lag", "why", "slow", "consumer")):
        return {"steps": [step("Grep", "max.poll in consumer/"), step("Read", "runbooks/consumer-lag.md")],
                "result": ("Simulated finding\nGroup payments-enricher is rebalancing repeatedly. "
                           "Batches of 500 records exceed max.poll.interval.ms under load.\n"
                           "Suggested change: lower max.poll.records to 200."),
                "speech": "Likely cause is repeated rebalancing from oversized batches. "
                          "I suggest a smaller poll size. Details are on screen."}
    return {"steps": [], "result": "This demo is scripted. Try: why is consumer lag up, fix it, then push it.",
            "speech": "That is outside this demo. Try asking about consumer lag."}


def resolve(card_id, approve):
    card = PENDING.pop(card_id, None)
    if not card or time.time() - card["created"] > APPROVAL_TTL:
        return {"steps": [], "result": "That card is no longer valid. Ask again.", "speech": "That approval expired."}
    audit("approval", tool=card["tool"], target=card["target"], approved=approve)
    word = "Approved" if approve else "Rejected"
    outcome = "The edit was simulated. No file changed." if approve else "Nothing changed."
    return {"steps": [], "result": f"{word}. {outcome}", "speech": f"{word}. {outcome}"}


def transcribe(wav):
    if not WHISPER or not Path(MODEL).exists():
        raise RuntimeError("Local speech-to-text is not set up. See README.md, or type your request.")
    if wav[:4] != b"RIFF" or wav[8:12] != b"WAVE":
        raise RuntimeError("Expected WAV audio.")
    with tempfile.TemporaryDirectory() as tmp:      # audio is deleted when this block exits
        path = Path(tmp) / "a.wav"
        path.write_bytes(wav)
        out = subprocess.run([WHISPER, "-m", MODEL, "-f", str(path), "-nt", "--prompt", VOCAB],
                             capture_output=True, text=True, timeout=60)
    if out.returncode:
        raise RuntimeError("whisper.cpp failed. Check the model path.")
    return " ".join(out.stdout.split())


class Handler(BaseHTTPRequestHandler):
    FILES = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
             "/app.css": ("app.css", "text/css")}

    def log_message(self, *args):
        pass

    def reply(self, code, body, kind="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        for name, value in (("Content-Type", f"{kind}; charset=utf-8"), ("Content-Length", str(len(data))),
                            ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
                            ("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'")):
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    def local_host(self):
        # blocks DNS rebinding: a hostile domain resolving to 127.0.0.1 sends its own Host
        port = self.server.server_address[1]
        return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")

    def do_GET(self):
        if not self.local_host():
            return self.reply(403, {"error": "forbidden"})
        if self.path not in self.FILES:
            return self.reply(404, {"error": "not found"})
        name, kind = self.FILES[self.path]
        data = (ROOT / "static" / name).read_bytes().replace(b"__TOKEN__", TOKEN.encode())
        self.reply(200, data, kind)

    def do_POST(self):
        origin_ok = self.headers.get("Origin") == f"http://{self.headers.get('Host')}"
        token_ok = secrets.compare_digest(self.headers.get("X-Token", "").encode("latin-1"), TOKEN.encode())
        if not (self.local_host() and origin_ok and token_ok):
            return self.reply(403, {"error": "forbidden. Reload the page."})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= MAX_BODY:
                return self.reply(413, {"error": "bad request size"})
            body = self.rfile.read(size)
            if self.path == "/api/transcribe":
                return self.reply(200, {"text": transcribe(body)})
            data = json.loads(body)
            if self.path == "/api/ask":
                return self.reply(200, ask(str(data["text"])[:2000]))
            if self.path == "/api/approve":
                return self.reply(200, resolve(str(data["id"]), data.get("approve") is True))
            return self.reply(404, {"error": "not found"})
        except RuntimeError as exc:
            self.reply(503, {"error": str(exc)})
        except (ValueError, KeyError, TypeError):
            self.reply(400, {"error": "bad request"})
        except subprocess.TimeoutExpired:
            self.reply(503, {"error": "transcription timed out"})


if __name__ == "__main__":
    print(f"Voice overlay demo on http://127.0.0.1:{PORT}  (agent is simulated)")
    print("Speech-to-text:", "ready" if WHISPER and Path(MODEL).exists() else "not set up, typing only")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
