"""SQLite persistence — single source of SQL. No Streamlit imports."""

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from meeting_hub import config

_SCHEMA = """
CREATE TABLE IF NOT EXISTS meetings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    meeting_date TEXT NOT NULL,
    meeting_time TEXT,
    department TEXT,
    created_at TEXT NOT NULL,
    source_type TEXT NOT NULL CHECK(source_type IN ('audio','text')),
    status TEXT NOT NULL DEFAULT 'draft',
    consent_all_confirmed INTEGER NOT NULL DEFAULT 0,
    attendee_list_confirmed INTEGER NOT NULL DEFAULT 0,
    narrative_summary TEXT,
    summary_engine TEXT,
    summary_warning TEXT,
    followup_suggested INTEGER NOT NULL DEFAULT 0,
    followup_topic TEXT,
    followup_time_text TEXT,
    followup_approved INTEGER NOT NULL DEFAULT 0,
    followup_scheduling_note TEXT,
    report_docx_path TEXT,
    report_pdf_path TEXT,
    email_subject TEXT,
    email_draft_path TEXT
);

CREATE TABLE IF NOT EXISTS attendees (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    meeting_id INTEGER NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    email TEXT,
    role_or_org TEXT,
    consent_notified INTEGER NOT NULL DEFAULT 0,
    included INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS transcript_segments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    meeting_id INTEGER NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
    segment_index INTEGER NOT NULL,
    speaker TEXT,
    start_time REAL,
    end_time REAL,
    text TEXT NOT NULL,
    confidence REAL NOT NULL,
    low_confidence INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS action_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    meeting_id INTEGER NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
    description TEXT NOT NULL,
    owner TEXT,
    owner_uncertain INTEGER NOT NULL DEFAULT 0,
    due_hint TEXT,
    source_snippet TEXT,
    reviewed INTEGER NOT NULL DEFAULT 0,
    trello_status TEXT NOT NULL DEFAULT 'not_previewed',
    trello_card_payload TEXT
);

CREATE TABLE IF NOT EXISTS decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    meeting_id INTEGER NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
    description TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS recordings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    meeting_id INTEGER NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
    original_filename TEXT,
    archive_path TEXT NOT NULL,
    file_size_bytes INTEGER,
    created_at TEXT NOT NULL
);
"""


@contextmanager
def get_connection():
    conn = sqlite3.connect(config.DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with get_connection() as conn:
        conn.executescript(_SCHEMA)
        # Migration for DBs created before meeting_time/department existed —
        # ALTER rather than drop, so any meetings already on disk survive.
        existing_cols = {row["name"] for row in conn.execute("PRAGMA table_info(meetings)")}
        if "meeting_time" not in existing_cols:
            conn.execute("ALTER TABLE meetings ADD COLUMN meeting_time TEXT")
        if "department" not in existing_cols:
            conn.execute("ALTER TABLE meetings ADD COLUMN department TEXT")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


# --- meetings ---


def create_meeting(
    name: str,
    meeting_date: str,
    source_type: str,
    meeting_time: str | None = None,
    department: str | None = None,
) -> int:
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO meetings "
            "(name, meeting_date, meeting_time, department, created_at, source_type) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (name, meeting_date, meeting_time, department, _now(), source_type),
        )
        return cur.lastrowid


def get_meeting(meeting_id: int) -> sqlite3.Row | None:
    with get_connection() as conn:
        return conn.execute(
            "SELECT * FROM meetings WHERE id = ?", (meeting_id,)
        ).fetchone()


def list_meetings() -> list[sqlite3.Row]:
    with get_connection() as conn:
        return conn.execute(
            "SELECT * FROM meetings ORDER BY created_at DESC"
        ).fetchall()


def update_meeting_fields(meeting_id: int, **fields) -> None:
    if not fields:
        return
    set_clause = ", ".join(f"{k} = ?" for k in fields)
    with get_connection() as conn:
        conn.execute(
            f"UPDATE meetings SET {set_clause} WHERE id = ?",
            (*fields.values(), meeting_id),
        )


# --- attendees ---


def add_attendees(meeting_id: int, attendees: list[dict]) -> None:
    with get_connection() as conn:
        conn.executemany(
            "INSERT INTO attendees (meeting_id, name, email, role_or_org) "
            "VALUES (?, ?, ?, ?)",
            [
                (meeting_id, a["name"], a.get("email"), a.get("role_or_org"))
                for a in attendees
            ],
        )


def get_attendees(meeting_id: int) -> list[sqlite3.Row]:
    with get_connection() as conn:
        return conn.execute(
            "SELECT * FROM attendees WHERE meeting_id = ? ORDER BY id", (meeting_id,)
        ).fetchall()


def update_attendee_consent(attendee_id: int, consent_notified: bool) -> None:
    with get_connection() as conn:
        conn.execute(
            "UPDATE attendees SET consent_notified = ? WHERE id = ?",
            (int(consent_notified), attendee_id),
        )


def update_attendee_included(attendee_id: int, included: bool) -> None:
    with get_connection() as conn:
        conn.execute(
            "UPDATE attendees SET included = ? WHERE id = ?",
            (int(included), attendee_id),
        )


# --- transcript segments ---


def save_transcript_segments(meeting_id: int, segments: list[dict]) -> None:
    with get_connection() as conn:
        conn.execute(
            "DELETE FROM transcript_segments WHERE meeting_id = ?", (meeting_id,)
        )
        conn.executemany(
            "INSERT INTO transcript_segments "
            "(meeting_id, segment_index, speaker, start_time, end_time, text, "
            "confidence, low_confidence) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    meeting_id,
                    s["index"],
                    s.get("speaker"),
                    s.get("start"),
                    s.get("end"),
                    s["text"],
                    s["confidence"],
                    int(s["low_confidence"]),
                )
                for s in segments
            ],
        )


def get_transcript_segments(meeting_id: int) -> list[sqlite3.Row]:
    with get_connection() as conn:
        return conn.execute(
            "SELECT * FROM transcript_segments WHERE meeting_id = ? "
            "ORDER BY segment_index",
            (meeting_id,),
        ).fetchall()


# --- action items ---


def save_action_items(meeting_id: int, items: list[dict]) -> None:
    with get_connection() as conn:
        conn.execute("DELETE FROM action_items WHERE meeting_id = ?", (meeting_id,))
        conn.executemany(
            "INSERT INTO action_items "
            "(meeting_id, description, owner, owner_uncertain, due_hint, "
            "source_snippet) VALUES (?, ?, ?, ?, ?, ?)",
            [
                (
                    meeting_id,
                    i["description"],
                    i.get("owner"),
                    int(i.get("owner_uncertain", False)),
                    i.get("due_hint"),
                    i.get("source_snippet", ""),
                )
                for i in items
            ],
        )


def get_action_items(meeting_id: int) -> list[sqlite3.Row]:
    with get_connection() as conn:
        return conn.execute(
            "SELECT * FROM action_items WHERE meeting_id = ? ORDER BY id",
            (meeting_id,),
        ).fetchall()


def update_action_item(action_item_id: int, **fields) -> None:
    if not fields:
        return
    set_clause = ", ".join(f"{k} = ?" for k in fields)
    with get_connection() as conn:
        conn.execute(
            f"UPDATE action_items SET {set_clause} WHERE id = ?",
            (*fields.values(), action_item_id),
        )


# --- decisions ---


def save_decisions(meeting_id: int, decisions: list[str]) -> None:
    with get_connection() as conn:
        conn.execute("DELETE FROM decisions WHERE meeting_id = ?", (meeting_id,))
        conn.executemany(
            "INSERT INTO decisions (meeting_id, description) VALUES (?, ?)",
            [(meeting_id, d) for d in decisions],
        )


def get_decisions(meeting_id: int) -> list[sqlite3.Row]:
    with get_connection() as conn:
        return conn.execute(
            "SELECT * FROM decisions WHERE meeting_id = ? ORDER BY id", (meeting_id,)
        ).fetchall()


# --- recordings ---


def create_recording(
    meeting_id: int, original_filename: str | None, archive_path: str, size: int
) -> int:
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO recordings "
            "(meeting_id, original_filename, archive_path, file_size_bytes, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (meeting_id, original_filename, archive_path, size, _now()),
        )
        return cur.lastrowid


def get_recording(recording_id: int) -> sqlite3.Row | None:
    with get_connection() as conn:
        return conn.execute(
            "SELECT * FROM recordings WHERE id = ?", (recording_id,)
        ).fetchone()


def list_recordings(meeting_id: int | None = None) -> list[sqlite3.Row]:
    with get_connection() as conn:
        if meeting_id is not None:
            return conn.execute(
                "SELECT * FROM recordings WHERE meeting_id = ? ORDER BY created_at",
                (meeting_id,),
            ).fetchall()
        return conn.execute(
            "SELECT * FROM recordings ORDER BY created_at"
        ).fetchall()


def delete_recording_row(recording_id: int) -> None:
    with get_connection() as conn:
        conn.execute("DELETE FROM recordings WHERE id = ?", (recording_id,))


def list_recordings_older_than(days: int) -> list[sqlite3.Row]:
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    with get_connection() as conn:
        return conn.execute(
            "SELECT * FROM recordings WHERE created_at < ? ORDER BY created_at",
            (cutoff,),
        ).fetchall()
