"""
modules/database.py — SQLite layer for job tracking
"""

import sqlite3
import json
from datetime import datetime
from pathlib import Path
from config import DB_PATH


def get_conn():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_conn()
    cur = conn.cursor()

    cur.executescript("""
    CREATE TABLE IF NOT EXISTS jobs (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        job_id          TEXT UNIQUE,          -- board-specific unique ID
        title           TEXT NOT NULL,
        company         TEXT NOT NULL,
        location        TEXT,
        job_type        TEXT,                 -- Full-time / Part-time / Contract
        experience_level TEXT,
        salary          TEXT,
        description     TEXT,
        url             TEXT,
        source          TEXT,                 -- linkedin / indeed / glassdoor etc.
        match_score     INTEGER DEFAULT 0,
        date_found      TEXT,
        status          TEXT DEFAULT 'new',   -- new/reviewed/tailoring/ready/applied/interview/rejected/offer/ghosted
        notes           TEXT,
        date_posted     TEXT,
        created_at      TEXT DEFAULT (datetime('now')),
        updated_at      TEXT DEFAULT (datetime('now'))
    );

    CREATE TABLE IF NOT EXISTS applications (
        id                  INTEGER PRIMARY KEY AUTOINCREMENT,
        job_id              TEXT NOT NULL,
        resume_path         TEXT,
        cover_letter_path   TEXT,
        jd_path             TEXT,
        ai_summary          TEXT,             -- AI-generated match summary
        tailoring_notes     TEXT,             -- what the AI changed
        applied_at          TEXT,
        application_method  TEXT,             -- portal / email / linkedin-easy-apply
        confirmation_number TEXT,
        gmail_thread_id     TEXT,
        created_at          TEXT DEFAULT (datetime('now')),
        FOREIGN KEY (job_id) REFERENCES jobs(job_id)
    );

    CREATE TABLE IF NOT EXISTS tracking (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        job_id      TEXT NOT NULL,
        status      TEXT NOT NULL,
        note        TEXT,
        changed_at  TEXT DEFAULT (datetime('now')),
        FOREIGN KEY (job_id) REFERENCES jobs(job_id)
    );
    """)

    # Migration: add date_posted if missing (for existing DBs)
    try:
        cur.execute("ALTER TABLE jobs ADD COLUMN date_posted TEXT DEFAULT ''")
        conn.commit()
    except Exception:
        pass  # Column already exists

    conn.commit()
    conn.close()


# ── Jobs ───────────────────────────────────────────────────────────────────

def insert_job(job: dict) -> bool:
    """Insert a new job. Returns True if inserted, False if already exists."""
    conn = get_conn()
    try:
        conn.execute("""
            INSERT INTO jobs (job_id, title, company, location, job_type,
                experience_level, salary, description, url, source, match_score, date_found, date_posted, status)
            VALUES (:job_id, :title, :company, :location, :job_type,
                :experience_level, :salary, :description, :url, :source,
                :match_score, :date_found, :date_posted, 'new')
        """, {**job, "date_posted": job.get("date_posted", "")})
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()


def job_exists(job_id: str) -> bool:
    conn = get_conn()
    row = conn.execute("SELECT 1 FROM jobs WHERE job_id=?", (job_id,)).fetchone()
    conn.close()
    return row is not None


def get_jobs(status=None, source=None, limit=200) -> list:
    conn = get_conn()
    query = "SELECT * FROM jobs WHERE 1=1"
    params = []
    if status:
        query += " AND status=?"
        params.append(status)
    if source:
        query += " AND source=?"
        params.append(source)
    query += " ORDER BY match_score DESC, created_at DESC LIMIT ?"
    params.append(limit)
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_job(job_id: str) -> dict | None:
    conn = get_conn()
    row = conn.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def update_job_status(job_id: str, status: str, note: str = ""):
    conn = get_conn()
    conn.execute("UPDATE jobs SET status=?, updated_at=datetime('now') WHERE job_id=?",
                 (status, job_id))
    conn.execute("INSERT INTO tracking (job_id, status, note) VALUES (?,?,?)",
                 (job_id, status, note))
    conn.commit()
    conn.close()


def update_job_notes(job_id: str, notes: str):
    conn = get_conn()
    conn.execute("UPDATE jobs SET notes=?, updated_at=datetime('now') WHERE job_id=?",
                 (notes, job_id))
    conn.commit()
    conn.close()


def delete_job(job_id: str):
    conn = get_conn()
    conn.execute("DELETE FROM jobs WHERE job_id=?", (job_id,))
    conn.execute("DELETE FROM applications WHERE job_id=?", (job_id,))
    conn.execute("DELETE FROM tracking WHERE job_id=?", (job_id,))
    conn.commit()
    conn.close()


# ── Applications ───────────────────────────────────────────────────────────

def insert_application(app: dict):
    conn = get_conn()
    conn.execute("""
        INSERT OR REPLACE INTO applications
            (job_id, resume_path, cover_letter_path, jd_path,
             ai_summary, tailoring_notes, applied_at, application_method,
             confirmation_number, gmail_thread_id)
        VALUES
            (:job_id, :resume_path, :cover_letter_path, :jd_path,
             :ai_summary, :tailoring_notes, :applied_at, :application_method,
             :confirmation_number, :gmail_thread_id)
    """, app)
    conn.commit()
    conn.close()


def get_application(job_id: str) -> dict | None:
    conn = get_conn()
    row = conn.execute("SELECT * FROM applications WHERE job_id=?", (job_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


# ── Stats ──────────────────────────────────────────────────────────────────

def get_stats() -> dict:
    conn = get_conn()
    stats = {}
    for status in ["new", "reviewed", "tailoring", "ready", "applied",
                   "interview", "rejected", "offer", "ghosted"]:
        row = conn.execute("SELECT COUNT(*) as c FROM jobs WHERE status=?",
                           (status,)).fetchone()
        stats[status] = row["c"]
    stats["total"] = sum(stats.values())
    conn.close()
    return stats


def get_timeline() -> list:
    conn = get_conn()
    rows = conn.execute("""
        SELECT t.changed_at, t.status, t.note, j.title, j.company
        FROM tracking t JOIN jobs j ON t.job_id = j.job_id
        ORDER BY t.changed_at DESC LIMIT 50
    """).fetchall()
    conn.close()
    return [dict(r) for r in rows]
