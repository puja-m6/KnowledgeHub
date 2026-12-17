import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).resolve().parents[3] / "storage" / "application.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS reviews (
    review_id TEXT PRIMARY KEY, case_id TEXT, thread_id TEXT,
    ai_recommendation TEXT, rationale TEXT, evidence_refs TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS decisions (
    review_id TEXT PRIMARY KEY, decision TEXT, reviewer_id TEXT, reason TEXT,
    new_recommendation TEXT, missing_items TEXT, decided_at TEXT);
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT, event TEXT, actor TEXT,
    old_status TEXT, new_status TEXT, detail TEXT, timestamp TEXT);
CREATE TABLE IF NOT EXISTS preferences (
    user_id TEXT, key TEXT, value TEXT, PRIMARY KEY (user_id, key));
CREATE TABLE IF NOT EXISTS tool_calls (
    id INTEGER PRIMARY KEY AUTOINCREMENT, ref TEXT, tool TEXT, attempt INTEGER,
    category TEXT, error_type TEXT, outcome TEXT, seconds REAL, timestamp TEXT);
CREATE TABLE IF NOT EXISTS idempotency (
    key TEXT PRIMARY KEY, claim_id TEXT, review_id TEXT);
"""


def execute(sql, params=()):
    """Returns (rows, rowcount). The 5 second timeout is the database call timeout."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=5)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    cursor = conn.execute(sql, params)
    rows = [dict(r) for r in cursor.fetchall()]
    count = cursor.rowcount
    conn.commit()
    conn.close()
    return rows, count


def run(sql, params=()):
    return execute(sql, params)[0]


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def add_event(case_id, event, actor, old_status, new_status, detail=""):
    run("INSERT INTO audit (case_id, event, actor, old_status, new_status, detail, timestamp) VALUES (?,?,?,?,?,?,?)",
        (case_id, event, actor, old_status, new_status, detail, now()))


def get_events(case_id):
    return run("SELECT * FROM audit WHERE case_id = ? ORDER BY id", (case_id,))


def save_review(review_id, case_id, thread_id, recommendation, rationale, evidence_refs):
    run("INSERT INTO reviews VALUES (?,?,?,?,?,?,?)",
        (review_id, case_id, thread_id, recommendation, rationale, json.dumps(evidence_refs), now()))


def get_review(review_id):
    rows = run("SELECT * FROM reviews WHERE review_id = ?", (review_id,))
    if not rows:
        return None
    return {**rows[0], "evidence_refs": json.loads(rows[0]["evidence_refs"])}


def save_decision(review_id, d):
    run("INSERT INTO decisions VALUES (?,?,?,?,?,?,?)",
        (review_id, d["decision"], d["reviewer_id"], d["reason"], d["new_recommendation"],
         json.dumps(d["missing_items"]), now()))


def get_decision(review_id):
    rows = run("SELECT * FROM decisions WHERE review_id = ?", (review_id,))
    return rows[0] if rows else None


def log_tool_call(ref, tool, attempt, category, error_type, outcome, seconds):
    run("INSERT INTO tool_calls (ref, tool, attempt, category, error_type, outcome, seconds, timestamp) VALUES (?,?,?,?,?,?,?,?)",
        (ref, tool, attempt, category, error_type, outcome, seconds, now()))


def get_tool_calls(ref):
    return run("SELECT tool, attempt, category, error_type, outcome, seconds FROM tool_calls WHERE ref = ? ORDER BY id", (ref,))


def reserve_idempotency(key, claim_id):
    """True if this request now owns the key. False if the key was already taken."""
    return execute("INSERT OR IGNORE INTO idempotency VALUES (?,?,'')", (key, claim_id))[1] == 1


def get_idempotency(key):
    rows = run("SELECT * FROM idempotency WHERE key = ?", (key,))
    return rows[0] if rows else None


def set_idempotency_review(key, review_id):
    run("UPDATE idempotency SET review_id = ? WHERE key = ?", (review_id, key))


def release_idempotency(key):
    run("DELETE FROM idempotency WHERE key = ? AND review_id = ''", (key,))   # lets the client retry a failed request
