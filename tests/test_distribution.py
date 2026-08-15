import email
import json
from pathlib import Path

from meeting_hub import config, db, distribution, report


def test_distribution_module_never_imports_smtplib():
    source = Path("meeting_hub/distribution.py").read_text()
    assert "import smtplib" not in source


def _make_meeting(meeting_time: str | None = None) -> int:
    meeting_id = db.create_meeting(
        "Distribution Test", "2026-08-12", "text", meeting_time=meeting_time
    )
    db.add_attendees(meeting_id, [{"name": "Alice", "email": "alice@example.com"}])
    db.save_action_items(
        meeting_id,
        [
            {
                "description": "Send follow-up doc",
                "owner": "Bob",
                "owner_uncertain": True,
                "due_hint": None,
                "source_snippet": "Bob, can you send the doc?",
            }
        ],
    )
    db.save_decisions(meeting_id, [])
    db.update_meeting_fields(
        meeting_id, narrative_summary="Narrative.", summary_engine="heuristic"
    )
    return meeting_id


def test_eml_draft_is_parseable_and_never_sent(tmp_path):
    meeting_id = _make_meeting()
    data = report.build_report_data(meeting_id)
    subject, body = distribution.build_email_draft(data)

    out_path = tmp_path / "draft.eml"
    distribution.save_email_eml(subject, body, ["alice@example.com"], [], out_path)

    assert out_path.exists()
    parsed = email.message_from_bytes(out_path.read_bytes())
    assert parsed["Subject"] == subject
    assert "alice@example.com" in parsed["To"]


def test_trello_card_embeds_meeting_name_and_date_and_uncertain_flag():
    meeting_id = _make_meeting()
    meeting = dict(db.get_meeting(meeting_id))
    item = dict(db.get_action_items(meeting_id)[0])

    payload = distribution.build_trello_card(item, meeting)
    assert meeting["name"] in payload["desc"]
    assert meeting["meeting_date"] in payload["desc"]
    assert "UNCONFIRMED" in payload["desc"]


def test_push_to_trello_writes_local_log_only():
    meeting_id = _make_meeting()
    meeting = dict(db.get_meeting(meeting_id))
    item = dict(db.get_action_items(meeting_id)[0])

    payload = distribution.push_action_item_to_trello(item, meeting, dry_run=True)

    assert config.TRELLO_LOG_PATH.exists()
    lines = config.TRELLO_LOG_PATH.read_text().splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0])["name"] == payload["name"]


def test_email_and_trello_include_meeting_time_when_set():
    meeting_id = _make_meeting(meeting_time="14:00")
    meeting = dict(db.get_meeting(meeting_id))
    item = dict(db.get_action_items(meeting_id)[0])
    data = report.build_report_data(meeting_id)

    subject, body = distribution.build_email_draft(data)
    assert "14:00" in subject

    payload = distribution.build_trello_card(item, meeting)
    assert "14:00" in payload["desc"]


def test_push_to_trello_real_api_is_not_implemented():
    meeting_id = _make_meeting()
    meeting = dict(db.get_meeting(meeting_id))
    item = dict(db.get_action_items(meeting_id)[0])

    try:
        distribution.push_action_item_to_trello(item, meeting, dry_run=False)
        assert False, "expected NotImplementedError"
    except NotImplementedError:
        pass
