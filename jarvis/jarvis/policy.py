"""The autonomy boundary. Every side effect goes through here; the model cannot reach past it.

AUTO     : label mail, save a draft, hold time on own calendar (no guests), local tasks and notes
APPROVAL : send mail, any calendar invite with guests
NEVER    : delete, trash, filters, forwarding, payments, publishing (no code path exists)
"""
import json
import re
from datetime import datetime

from . import config, store

ADDRESS = re.compile(r"^[^@\s,<>]+@[^@\s,<>]+\.[^@\s,<>]+$")


def no_em_dash(text: str) -> str:
    return re.sub(r"\s*—\s*", ", ", text)


def clean_email(args: dict) -> dict:
    p = {k: str(args.get(k, "")).strip() for k in ("to", "cc", "subject", "body", "thread_id", "in_reply_to")}
    for field in ("to", "cc"):
        parts = [a.strip() for a in p[field].split(",") if a.strip()]
        if not all(ADDRESS.match(a) for a in parts):
            raise ValueError(f"{field}: plain addresses only, comma separated")
        p[field] = ", ".join(parts)
    if not p["to"] or not p["body"]:
        raise ValueError("to and body are required")
    if "\n" in p["subject"] or "\n" in p["in_reply_to"]:
        raise ValueError("no newlines in headers")
    p["subject"], p["body"] = no_em_dash(p["subject"]), no_em_dash(p["body"])
    return p


def clean_event(args: dict) -> dict:
    start, end = datetime.fromisoformat(args["start"]), datetime.fromisoformat(args["end"])
    if end <= start:
        raise ValueError("end must be after start")
    guests = [a.strip() for a in args.get("attendees", "").split(",") if a.strip()]
    if not all(ADDRESS.match(a) for a in guests):
        raise ValueError("attendees: plain addresses, comma separated")
    return {"title": str(args["title"])[:200], "start": args["start"], "end": args["end"], "attendees": guests}


def calendar_request(google, args) -> str:
    p = clean_event(args)
    if p["attendees"]:
        return f"Queued for approval as #{store.propose('invite', p)}. NOT sent yet."
    google.create_event(p)
    store.audit("auto_hold", p)
    return "Hold created on own calendar."


def describe(action) -> str:
    """Full preview built from the stored payload, never from model prose."""
    p = json.loads(action["payload"])
    if action["kind"] == "email":
        reply = "\n(reply in existing thread)" if p.get("thread_id") else ""
        return (f"#{action['id']} SEND EMAIL{reply}\nTo: {p['to']}\nCc: {p['cc'] or '-'}\n"
                f"Subject: {p['subject']}\n\n{p['body']}")
    return (f"#{action['id']} SEND INVITE ({config.TZ})\n{p['title']}\n{p['start']} to {p['end']}\n"
            f"Guests: {', '.join(p['attendees'])}")


def decide(google, action_id: int, approve: bool) -> str:
    """Only ever called by the human-facing interfaces, never exposed as a tool."""
    action = store.get(action_id)
    if not action or not store.claim(action_id, "approved" if approve else "rejected"):
        return f"#{action_id} is not pending (already handled or expired)."
    if not approve:
        store.audit("rejected", {"id": action_id})
        return f"#{action_id} rejected."
    payload = json.loads(action["payload"])
    try:
        run = google.send if action["kind"] == "email" else google.create_event
        store.finish(action_id, "executed", str(run(payload)))
        return f"#{action_id} sent."
    except Exception as exc:  # no auto retry: a timeout may still have delivered
        store.finish(action_id, "failed", repr(exc))
        return f"#{action_id} failed ({type(exc).__name__}). Check Sent / Calendar before retrying."
