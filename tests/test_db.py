from meeting_hub import db


def test_meeting_round_trips_across_a_fresh_connection():
    meeting_id = db.create_meeting("Test Meeting", "2026-08-12", "text")
    db.add_attendees(
        meeting_id, [{"name": "Alice", "email": "alice@example.com"}, {"name": "Bob"}]
    )
    db.save_transcript_segments(
        meeting_id,
        [
            {
                "index": 0,
                "speaker": "Alice",
                "start": None,
                "end": None,
                "text": "Hello",
                "confidence": 1.0,
                "low_confidence": False,
            }
        ],
    )
    db.update_meeting_fields(meeting_id, status="transcribed")

    # get_connection() opens and closes a fresh sqlite3 connection every call,
    # so re-reading here proves the write actually persisted to disk.
    reloaded = db.get_meeting(meeting_id)
    assert reloaded["name"] == "Test Meeting"
    assert reloaded["status"] == "transcribed"

    attendees = db.get_attendees(meeting_id)
    assert {a["name"] for a in attendees} == {"Alice", "Bob"}

    segments = db.get_transcript_segments(meeting_id)
    assert len(segments) == 1
    assert segments[0]["text"] == "Hello"


def test_meeting_time_and_department_round_trip():
    meeting_id = db.create_meeting(
        "Sprint Planning", "2026-08-15", "text", meeting_time="14:00", department="IT"
    )
    reloaded = db.get_meeting(meeting_id)
    assert reloaded["meeting_time"] == "14:00"
    assert reloaded["department"] == "IT"


def test_meeting_time_and_department_default_to_none():
    meeting_id = db.create_meeting("Untyped Meeting", "2026-08-15", "text")
    reloaded = db.get_meeting(meeting_id)
    assert reloaded["meeting_time"] is None
    assert reloaded["department"] is None


def test_init_db_migrates_missing_columns_without_losing_data():
    # Simulate a DB created before meeting_time/department existed.
    with db.get_connection() as conn:
        conn.execute("DROP TABLE meetings")
        conn.execute(
            """
            CREATE TABLE meetings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                meeting_date TEXT NOT NULL,
                created_at TEXT NOT NULL,
                source_type TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'draft'
            )
            """
        )
        conn.execute(
            "INSERT INTO meetings (name, meeting_date, created_at, source_type) "
            "VALUES ('Legacy Meeting', '2026-01-01', '2026-01-01T00:00:00', 'text')"
        )

    db.init_db()  # should ALTER TABLE, not fail, and keep the existing row

    with db.get_connection() as conn:
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(meetings)")}
    assert "meeting_time" in cols
    assert "department" in cols

    meetings = db.list_meetings()
    assert len(meetings) == 1
    assert meetings[0]["name"] == "Legacy Meeting"
    assert meetings[0]["meeting_time"] is None
    assert meetings[0]["department"] is None


def test_recordings_older_than_filters_by_created_at(monkeypatch):
    meeting_id = db.create_meeting("Test Meeting", "2026-08-12", "audio")
    recording_id = db.create_recording(meeting_id, "call.wav", "/tmp/call.wav", 1234)

    assert db.list_recordings_older_than(1000) == []

    # Backdate created_at directly, the same technique a real-audio tester
    # uses to exercise bulk-delete-by-age without waiting real days.
    with db.get_connection() as conn:
        conn.execute(
            "UPDATE recordings SET created_at = '2000-01-01T00:00:00+00:00' "
            "WHERE id = ?",
            (recording_id,),
        )

    old = db.list_recordings_older_than(1)
    assert len(old) == 1
    assert old[0]["id"] == recording_id
