"""Orchestration glue — the one module the Streamlit UI and the test suite
both call. Each function is one wizard-step transition; every write goes
through to the database immediately so a meeting survives a process
restart and can be reopened mid-wizard from Browse Past Meetings.
"""

import json
from pathlib import Path

from meeting_hub import archive, config, db, distribution, report, summarization, transcription
from meeting_hub.models import FollowUpCandidate, Summary, TranscriptSegment


def start_meeting(
    name: str,
    meeting_date: str,
    source_type: str,
    attendees_raw: list[dict],
    meeting_time: str | None = None,
    department: str | None = None,
) -> int:
    meeting_id = db.create_meeting(
        name, meeting_date, source_type, meeting_time=meeting_time, department=department
    )
    if attendees_raw:
        db.add_attendees(meeting_id, attendees_raw)
    return meeting_id


def run_transcription(
    meeting_id: int,
    source_type: str,
    audio_path: str | None = None,
    text: str | None = None,
) -> list[TranscriptSegment]:
    segments = transcription.transcribe(
        source_type, audio_path=audio_path, text_input=text
    )
    db.save_transcript_segments(
        meeting_id,
        [
            {
                "index": s.index,
                "speaker": s.speaker,
                "start": s.start,
                "end": s.end,
                "text": s.text,
                "confidence": s.confidence,
                "low_confidence": s.low_confidence,
            }
            for s in segments
        ],
    )
    if source_type == "audio" and audio_path:
        archive.archive_recording(meeting_id, audio_path, Path(audio_path).name)
    db.update_meeting_fields(meeting_id, status="transcribed")
    return segments


def _segments_from_db(meeting_id: int) -> list[TranscriptSegment]:
    return [
        TranscriptSegment(
            index=r["segment_index"],
            speaker=r["speaker"],
            text=r["text"],
            start=r["start_time"],
            end=r["end_time"],
            confidence=r["confidence"],
            low_confidence=bool(r["low_confidence"]),
        )
        for r in db.get_transcript_segments(meeting_id)
    ]


def run_summarization(meeting_id: int, api_key: str | None) -> Summary:
    meeting = db.get_meeting(meeting_id)
    segments = _segments_from_db(meeting_id)
    summary = summarization.summarize(
        meeting["name"], meeting["meeting_date"], segments, api_key
    )

    db.save_action_items(
        meeting_id,
        [
            {
                "description": ai.description,
                "owner": ai.owner,
                "owner_uncertain": ai.owner_uncertain,
                "due_hint": ai.due_hint,
                "source_snippet": ai.source_snippet,
            }
            for ai in summary.action_items
        ],
    )
    db.save_decisions(meeting_id, [d.description for d in summary.decisions])
    db.update_meeting_fields(
        meeting_id,
        narrative_summary=summary.narrative,
        summary_engine=summary.engine,
        summary_warning=summary.warning,
        status="summarized",
    )
    return summary


def confirm_consent(meeting_id: int, consent_map: dict[int, bool]) -> None:
    for attendee_id, notified in consent_map.items():
        db.update_attendee_consent(attendee_id, notified)
    attendees = db.get_attendees(meeting_id)
    all_confirmed = bool(attendees) and all(a["consent_notified"] for a in attendees)
    db.update_meeting_fields(meeting_id, consent_all_confirmed=int(all_confirmed))


def confirm_attendee_list(meeting_id: int, included_map: dict[int, bool]) -> None:
    for attendee_id, included in included_map.items():
        db.update_attendee_included(attendee_id, included)
    db.update_meeting_fields(
        meeting_id, attendee_list_confirmed=1, status="attendees_confirmed"
    )


def generate_report(meeting_id: int) -> tuple[Path, Path]:
    data = report.build_report_data(meeting_id)
    out_dir = config.REPORTS_DIR / str(meeting_id)
    docx_path = report.export_docx(data, out_dir / "report.docx")
    pdf_path = report.export_pdf(data, out_dir / "report.pdf")
    db.update_meeting_fields(
        meeting_id,
        report_docx_path=str(docx_path),
        report_pdf_path=str(pdf_path),
        status="reported",
    )
    return docx_path, pdf_path


def preview_email(meeting_id: int, to_addrs: list[str]) -> tuple[str, str, Path]:
    meeting = db.get_meeting(meeting_id)
    assert meeting["attendee_list_confirmed"], (
        "Attendee list must be confirmed before distribution"
    )
    data = report.build_report_data(meeting_id)
    subject, body = distribution.build_email_draft(data)
    attachments = [
        p for p in (meeting["report_docx_path"], meeting["report_pdf_path"]) if p
    ]
    out_path = config.OUTBOX_DIR / f"meeting_{meeting_id}.eml"
    distribution.save_email_eml(subject, body, to_addrs, attachments, out_path)
    db.update_meeting_fields(
        meeting_id, email_subject=subject, email_draft_path=str(out_path)
    )
    return subject, body, out_path


def preview_all_trello_cards(meeting_id: int) -> list[dict]:
    meeting = db.get_meeting(meeting_id)
    assert meeting["attendee_list_confirmed"], (
        "Attendee list must be confirmed before distribution"
    )
    meeting_dict = dict(meeting)
    payloads = []
    for item in db.get_action_items(meeting_id):
        payload = distribution.push_action_item_to_trello(
            dict(item), meeting_dict, dry_run=True
        )
        db.update_action_item(
            item["id"],
            trello_status="previewed",
            trello_card_payload=json.dumps(payload),
        )
        payloads.append(payload)
    return payloads


def approve_followup(meeting_id: int, chosen: FollowUpCandidate | None) -> str | None:
    if chosen is None:
        db.update_meeting_fields(meeting_id, followup_suggested=0, followup_approved=0)
        return None

    db.update_meeting_fields(
        meeting_id,
        followup_suggested=1,
        followup_topic=chosen.topic,
        followup_time_text=chosen.time_text,
        followup_approved=1,
    )
    meeting = db.get_meeting(meeting_id)
    note = distribution.build_followup_scheduling_suggestion(dict(meeting))
    db.update_meeting_fields(meeting_id, followup_scheduling_note=note)
    return note


def load_meeting_into_session(meeting_id: int) -> dict:
    meeting = db.get_meeting(meeting_id)
    if meeting is None:
        raise ValueError(f"No meeting with id {meeting_id}")
    return {
        "meeting_id": meeting_id,
        "meeting": dict(meeting),
        "attendees": [dict(a) for a in db.get_attendees(meeting_id)],
        "segments": [dict(s) for s in db.get_transcript_segments(meeting_id)],
        "action_items": [dict(i) for i in db.get_action_items(meeting_id)],
        "decisions": [dict(d) for d in db.get_decisions(meeting_id)],
        "recordings": [dict(r) for r in db.list_recordings(meeting_id)],
    }
