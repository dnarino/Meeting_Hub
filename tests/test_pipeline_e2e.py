from meeting_hub import db, pipeline


def test_full_wizard_pipeline_against_sample_transcript(sample_transcript_text):
    meeting_id = pipeline.start_meeting(
        "Q3 Website Redesign — Client Check-in",
        "2026-08-12",
        "text",
        [
            {"name": "Laura Restrepo", "email": "laura@example.com"},
            {"name": "Diego Fernández", "email": "diego@example.com"},
            {"name": "Marta Suárez", "email": "marta@example.com"},
            {"name": "Tomás Rivera", "email": None},
        ],
    )

    segments = pipeline.run_transcription(
        meeting_id, "text", text=sample_transcript_text
    )
    assert len(segments) > 0
    assert db.get_meeting(meeting_id)["status"] == "transcribed"

    summary = pipeline.run_summarization(meeting_id, api_key=None)
    assert summary.engine == "heuristic"
    assert db.get_meeting(meeting_id)["status"] == "summarized"
    assert db.get_action_items(meeting_id)

    attendees = db.get_attendees(meeting_id)
    # Leave one attendee unconfirmed — the spec says this warns, never blocks.
    consent_map = {a["id"]: True for a in attendees[:-1]}
    consent_map[attendees[-1]["id"]] = False
    pipeline.confirm_consent(meeting_id, consent_map)
    assert not db.get_meeting(meeting_id)["consent_all_confirmed"]

    included_map = {a["id"]: True for a in attendees}
    pipeline.confirm_attendee_list(meeting_id, included_map)
    meeting = db.get_meeting(meeting_id)
    assert meeting["attendee_list_confirmed"]
    assert meeting["status"] == "attendees_confirmed"

    docx_path, pdf_path = pipeline.generate_report(meeting_id)
    assert docx_path.exists()
    assert pdf_path.exists()

    subject, body, eml_path = pipeline.preview_email(meeting_id, ["laura@example.com"])
    assert eml_path.exists()
    assert subject

    trello_payloads = pipeline.preview_all_trello_cards(meeting_id)
    assert trello_payloads
    for item in db.get_action_items(meeting_id):
        assert item["trello_status"] == "previewed"

    if summary.followup_candidates:
        note = pipeline.approve_followup(meeting_id, summary.followup_candidates[0])
        assert note is not None
        meeting = db.get_meeting(meeting_id)
        assert meeting["followup_approved"]

    reopened = pipeline.load_meeting_into_session(meeting_id)
    assert reopened["meeting"]["id"] == meeting_id
    assert reopened["action_items"]


def test_distribution_blocked_before_attendee_list_confirmed():
    meeting_id = pipeline.start_meeting(
        "Unconfirmed Meeting", "2026-08-12", "text", [{"name": "Alice"}]
    )
    pipeline.run_transcription(meeting_id, "text", text="Alice: Hello everyone.")
    pipeline.run_summarization(meeting_id, api_key=None)

    try:
        pipeline.preview_email(meeting_id, ["alice@example.com"])
        assert False, "expected AssertionError before attendee list is confirmed"
    except AssertionError:
        pass
