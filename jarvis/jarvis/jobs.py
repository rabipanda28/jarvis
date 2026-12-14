"""The four jobs. Edit the prompts and times here."""
from datetime import time

from . import config

ALL_DAYS = tuple(range(7))

JOBS = {
    "brief": {
        "at": [time(7, 30)], "days": ALL_DAYS,
        "prompt": "Daily brief, under 250 words: 1) decisions or replies that need me today, "
                  "2) today's calendar with clashes and prep needed, 3) tasks due or overdue, "
                  "4) one thing I am probably neglecting, only if the data shows it. "
                  "Look at unread mail from the last day and events for today and tomorrow."},
    "triage": {
        "at": [time(10, 15), time(14, 15), time(18, 15)], "days": ALL_DAYS,
        "prompt": "Triage: search 'in:inbox newer_than:2d -label:Jarvis-Action -label:Jarvis-Waiting "
                  "-label:Jarvis-FYI'. Label each. For action items that need a reply, read the thread and "
                  "save a draft. Flag calendar clashes over the next 7 days. Report only what needs me; "
                  "if nothing, reply exactly NOTHING."},
    "admin": {
        "at": [time(9, 0)], "days": (6,),   # Saturday
        "prompt": "Weekly personal admin: from mail in the last 14 days find bills, renewals, "
                  "notices and travel bookings. Check list_tasks to avoid duplicates, add tasks with "
                  "due dates, create calendar holds for travel. Never pay or confirm anything. Summarise."},
    "content": {
        "at": [time(18, 0)], "days": (0,),  # Sunday
        "prompt": "Weekly content session. Draft two LinkedIn posts for "
                  f"{config.ROLE} about {config.TOPICS}, from general "
                  "expertise only: nothing from mail, no employer internals. Save each with "
                  "save_content and summarise."},
}
