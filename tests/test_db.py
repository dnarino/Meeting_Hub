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
