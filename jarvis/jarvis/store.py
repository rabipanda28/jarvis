"""SQLite state: approval queue, audit log, tasks. The model has no access to the approval transitions."""
import json
import sqlite3
import time
from contextlib import closing

from . import config

APPROVAL_TTL = 24 * 3600

SCHEMA = """
CREATE TABLE IF NOT EXISTS actions(id INTEGER PRIMARY KEY, kind TEXT, payload TEXT,
  status TEXT DEFAULT 'pending', created REAL, notified INTEGER DEFAULT 0, result TEXT);
CREATE TABLE IF NOT EXISTS audit(ts REAL, event TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY, title TEXT, due TEXT, done INTEGER DEFAULT 0);
"""


def _run(sql, args=()):
    config.DATA.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(config.DATA / "jarvis.db", timeout=10)) as db, db:
        db.row_factory = sqlite3.Row
        db.executescript(SCHEMA)
        cur = db.execute(sql, args)
        return [dict(r) for r in cur.fetchall()], cur.lastrowid, cur.rowcount


def audit(event, detail):
    _run("INSERT INTO audit VALUES(?,?,?)", (time.time(), event, json.dumps(detail, default=str)[:4000]))


def propose(kind, payload) -> int:
    _, rowid, _ = _run("INSERT INTO actions(kind,payload,created) VALUES(?,?,?)",
                       (kind, json.dumps(payload), time.time()))
    audit("proposed", {"id": rowid, "kind": kind})
    return rowid


def get(action_id):
    rows, _, _ = _run("SELECT * FROM actions WHERE id=?", (action_id,))
    return rows[0] if rows else None


def pending(unnotified_only=False):
    _run("UPDATE actions SET status='expired' WHERE status='pending' AND created<?",
         (time.time() - APPROVAL_TTL,))
    extra = " AND notified=0" if unnotified_only else ""
    return _run(f"SELECT * FROM actions WHERE status='pending'{extra} ORDER BY id")[0]


def mark_notified(action_id):
    _run("UPDATE actions SET notified=1 WHERE id=?", (action_id,))


def claim(action_id, new_status) -> bool:
    """Atomic single-use transition out of 'pending'. A double tap or stale button returns False."""
    _, _, n = _run("UPDATE actions SET status=? WHERE id=? AND status='pending' AND created>=?",
                   (new_status, action_id, time.time() - APPROVAL_TTL))
    return n == 1


def finish(action_id, status, result):
    _run("UPDATE actions SET status=?, result=? WHERE id=?", (status, result[:500], action_id))
    audit(status, {"id": action_id, "result": result})


def add_task(title, due=""):
    return _run("INSERT INTO tasks(title,due) VALUES(?,?)", (title[:300], due[:40]))[1]


def open_tasks():
    return _run("SELECT id,title,due FROM tasks WHERE done=0 ORDER BY due='', due")[0]


def complete_task(task_id) -> bool:
    return _run("UPDATE tasks SET done=1 WHERE id=?", (task_id,))[2] == 1
