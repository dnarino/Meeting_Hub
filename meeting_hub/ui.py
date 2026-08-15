"""All Streamlit rendering lives here — one function per wizard step.
`app.py` is a thin router; every actual pipeline call goes through
`meeting_hub.pipeline`, which is also what the test suite exercises.
"""

import re
import tempfile
from pathlib import Path

import streamlit as st

from meeting_hub import archive, config, db, pipeline

STEP_NAMES = {
    1: "New Meeting / Upload",
    2: "Consent Checklist",
    3: "Transcription",
    4: "Summarization & Review",
    5: "Attendee List Confirmation",
    6: "Master Report & Distribution",
    7: "Archive & Manage Recordings",
}

_ATTENDEE_LINE_RE = re.compile(r"^(?P<name>[^<]+?)(?:\s*<(?P<email>[^>]+)>)?$")


def _parse_attendees(text: str) -> list[dict]:
    attendees = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        m = _ATTENDEE_LINE_RE.match(line)
        if m:
            attendees.append(
                {"name": m.group("name").strip(), "email": m.group("email")}
            )
        else:
            attendees.append({"name": line, "email": None})
    return attendees


def _goto(page: str, step: int | None = None) -> None:
    st.session_state.page = page
    if step is not None:
        st.session_state.step = step
    st.rerun()


def _reset_wizard_state() -> None:
    for key in ("meeting_id", "source_type", "audio_path", "text_input", "summary"):
        st.session_state.pop(key, None)
    st.session_state.step = 1


def _status_to_step(status: str) -> int:
    return {
        "draft": 2,
        "transcribed": 4,
        "summarized": 5,
        "attendees_confirmed": 6,
        "reported": 6,
    }.get(status, 1)


# --- Home ---


def render_home() -> None:
    st.title("Meeting Hub")
    st.caption(
        "Record → transcribe → summarize → confirm → distribute. "
        "Nothing is sent, pushed, or scheduled without your explicit confirmation."
    )

    if st.button("+ New Meeting", type="primary"):
        _reset_wizard_state()
        _goto("wizard", 1)

    st.subheader("Past Meetings")
    meetings = db.list_meetings()
    if not meetings:
        st.info("No meetings yet. Start a new one above.")
        return

    for m in meetings:
        cols = st.columns([3, 2, 2, 1])
        cols[0].write(f"**{m['name']}**")
        cols[1].write(m["meeting_date"])
        cols[2].write(m["status"])
        if cols[3].button("Open", key=f"open_{m['id']}"):
            st.session_state.meeting_id = m["id"]
            st.session_state.source_type = m["source_type"]
            st.session_state.pop("summary", None)
            _goto("wizard", _status_to_step(m["status"]))


# --- Wizard shell ---


def render_wizard() -> None:
    step = st.session_state.get("step", 1)
    st.sidebar.title("Meeting Hub")
    if st.sidebar.button("← Home"):
        _goto("home")
    st.sidebar.markdown("---")
    for n, label in STEP_NAMES.items():
        marker = "▶" if n == step else ("✓" if n < step else " ")
        st.sidebar.write(f"{marker} {n}. {label}")

    st.header(f"Step {step}: {STEP_NAMES[step]}")

    {
        1: render_upload,
        2: render_consent,
        3: render_transcription,
        4: render_summarization,
        5: render_attendee_confirmation,
        6: render_report_and_distribution,
        7: render_archive_management,
    }[step]()


# --- Step 1 ---


def render_upload() -> None:
    name = st.text_input("Meeting name", value=st.session_state.get("new_name", ""))
    date = st.date_input("Meeting date")
    source_type = st.radio("Input type", ["Text script", "Audio file"], horizontal=True)

    audio_bytes = None
    audio_filename = None
    text_value = None

    if source_type == "Audio file":
        uploaded = st.file_uploader(
            "Upload a meeting recording",
            type=["wav", "mp3", "m4a", "ogg", "flac", "webm"],
        )
        if uploaded is not None:
            audio_bytes = uploaded.getvalue()
            audio_filename = uploaded.name
    else:
        text_value = st.text_area(
            "Paste a transcript or script",
            value=st.session_state.get("new_text", ""),
            height=250,
            placeholder="**Speaker Name:** what they said\n**Other Speaker:** ...",
        )

    attendees_text = st.text_area(
        "Attendees (one per line, e.g. 'Jane Doe <jane@example.com>' or just a name)",
        value=st.session_state.get("new_attendees", ""),
        height=120,
    )

    if st.button("Start Meeting", type="primary"):
        if not name.strip():
            st.error("Meeting name is required.")
            return
        attendees_raw = _parse_attendees(attendees_text)
        if not attendees_raw:
            st.error("At least one attendee is required.")
            return

        internal_source_type = "audio" if source_type == "Audio file" else "text"
        if internal_source_type == "audio" and not audio_bytes:
            st.error("Please upload an audio file.")
            return
        if internal_source_type == "text" and not text_value.strip():
            st.error("Please paste a transcript.")
            return

        meeting_id = pipeline.start_meeting(
            name.strip(), date.isoformat(), internal_source_type, attendees_raw
        )
        st.session_state.meeting_id = meeting_id
        st.session_state.source_type = internal_source_type

        if internal_source_type == "audio":
            suffix = Path(audio_filename).suffix or ".wav"
            fd, tmp_path = tempfile.mkstemp(suffix=suffix)
            with open(fd, "wb") as f:
                f.write(audio_bytes)
            st.session_state.audio_path = tmp_path
        else:
            st.session_state.text_input = text_value

        st.session_state.pop("transcribed_for", None)
        _goto("wizard", 2)


# --- Step 2 ---


def render_consent() -> None:
    meeting_id = st.session_state.meeting_id
    attendees = db.get_attendees(meeting_id)

    st.write(
        "Check off each attendee who was notified they're being recorded. "
        "You can continue even if some are unconfirmed — you'll get a warning "
        "before anything is shared externally."
    )

    consent_state = {}
    for a in attendees:
        consent_state[a["id"]] = st.checkbox(
            f"{a['name']} was notified about recording",
            value=bool(a["consent_notified"]),
            key=f"consent_{a['id']}",
        )

    if st.button("Continue", type="primary"):
        pipeline.confirm_consent(meeting_id, consent_state)
        _goto("wizard", 3)


# --- Step 3 ---


def render_transcription() -> None:
    meeting_id = st.session_state.meeting_id
    source_type = st.session_state.source_type

    if st.session_state.get("transcribed_for") != meeting_id:
        with st.spinner("Transcribing..."):
            pipeline.run_transcription(
                meeting_id,
                source_type,
                audio_path=st.session_state.get("audio_path"),
                text=st.session_state.get("text_input"),
            )
        st.session_state.transcribed_for = meeting_id

    segments = db.get_transcript_segments(meeting_id)
    if source_type == "audio":
        st.caption(
            "Audio transcription does not identify individual speakers — "
            "segments below are unattributed."
        )

    for seg in segments:
        prefix = "⚠️ **[LOW CONFIDENCE]** " if seg["low_confidence"] else ""
        speaker = f"**{seg['speaker']}:** " if seg["speaker"] else ""
        st.write(f"{prefix}{speaker}{seg['text']}")

    if st.button("Continue", type="primary"):
        _goto("wizard", 4)


# --- Step 4 ---


def render_summarization() -> None:
    meeting_id = st.session_state.meeting_id

    api_key = st.text_input(
        "Anthropic API key (optional — kept only for this session, never saved)",
        value=st.session_state.get("anthropic_api_key", ""),
        type="password",
    )
    st.session_state.anthropic_api_key = api_key
    st.caption(
        "With no key, a heuristic fallback keeps the app fully usable — "
        "clearly labeled below."
    )

    if st.button("Run Summarization", type="primary"):
        with st.spinner("Summarizing..."):
            summary = pipeline.run_summarization(meeting_id, api_key or None)
        st.session_state.summary = summary

    meeting = db.get_meeting(meeting_id)
    if not meeting["summary_engine"]:
        st.info("Run summarization to continue.")
        return

    engine_label = (
        "AI-generated (Claude)"
        if meeting["summary_engine"] == "claude"
        else "Heuristic fallback"
    )
    st.markdown(f"**Engine:** {engine_label}")
    if meeting["summary_warning"]:
        st.warning(meeting["summary_warning"])

    st.subheader("Action Items")
    for item in db.get_action_items(meeting_id):
        flag = " ⚠️ owner uncertain — review" if item["owner_uncertain"] else ""
        col1, col2 = st.columns([3, 1])
        col1.write(f"{item['description']}")
        new_owner = col2.text_input(
            f"Owner{flag}", value=item["owner"] or "", key=f"owner_{item['id']}"
        )
        if new_owner != (item["owner"] or ""):
            db.update_action_item(item["id"], owner=new_owner, owner_uncertain=0)

    st.subheader("Decisions")
    for d in db.get_decisions(meeting_id):
        st.write(f"- {d['description']}")

    st.subheader("Narrative")
    st.write(meeting["narrative_summary"])

    followup_candidates = (
        st.session_state.get("summary").followup_candidates
        if st.session_state.get("summary")
        else []
    )
    if followup_candidates:
        st.info(
            f"{len(followup_candidates)} possible follow-up meeting mention(s) "
            "detected — you'll choose whether to suggest one in Step 6."
        )

    if st.button("Continue", type="primary"):
        _goto("wizard", 5)


# --- Step 5 ---


def render_attendee_confirmation() -> None:
    meeting_id = st.session_state.meeting_id
    st.write(
        "Confirm who the report should go to. The app has no calendar data — "
        "only what you enter here."
    )
    attendees = db.get_attendees(meeting_id)
    included_state = {}
    for a in attendees:
        included_state[a["id"]] = st.checkbox(
            f"{a['name']}" + (f" <{a['email']}>" if a["email"] else ""),
            value=bool(a["included"]),
            key=f"included_{a['id']}",
        )

    if st.button("Confirm Attendee List", type="primary"):
        pipeline.confirm_attendee_list(meeting_id, included_state)
        _goto("wizard", 6)


# --- Step 6 ---


def render_report_and_distribution() -> None:
    meeting_id = st.session_state.meeting_id
    meeting = db.get_meeting(meeting_id)

    proceed_allowed = True
    if not meeting["consent_all_confirmed"]:
        st.warning(
            "⚠️ Not every attendee is confirmed as notified about recording. "
            "Do not share this output externally unless you've verified consent."
        )
        proceed_allowed = st.checkbox(
            "I acknowledge this and want to proceed anyway"
        )

    st.subheader("Master Report")
    if st.button("Generate Master Report", disabled=not proceed_allowed):
        docx_path, pdf_path = pipeline.generate_report(meeting_id)
        st.session_state.report_paths = (str(docx_path), str(pdf_path))
        st.success("Report generated.")

    if st.session_state.get("report_paths"):
        docx_path, pdf_path = st.session_state.report_paths
        c1, c2 = st.columns(2)
        c1.download_button(
            "Download .docx", data=Path(docx_path).read_bytes(), file_name="report.docx"
        )
        c2.download_button(
            "Download .pdf", data=Path(pdf_path).read_bytes(), file_name="report.pdf"
        )

    st.subheader("Follow-up Meeting")
    followup_candidates = (
        st.session_state.get("summary").followup_candidates
        if st.session_state.get("summary")
        else []
    )
    if not followup_candidates:
        st.caption(
            "No follow-up candidates from the last summarization run "
            "(re-run Step 4 to detect them again)."
        )
    else:
        options = ["None — do not suggest a follow-up"] + [
            f"{c.topic[:80]}... ({c.time_text or 'no time mentioned'})"
            for c in followup_candidates
        ]
        choice = st.radio("Suggest a follow-up based on:", options)
        if st.button("Approve Follow-up Suggestion", disabled=not proceed_allowed):
            if choice == options[0]:
                pipeline.approve_followup(meeting_id, None)
                st.info("No follow-up will be suggested.")
            else:
                idx = options.index(choice) - 1
                note = pipeline.approve_followup(meeting_id, followup_candidates[idx])
                st.success(note)

    st.subheader("Email")
    default_to = ", ".join(
        a["email"] for a in db.get_attendees(meeting_id) if a["included"] and a["email"]
    )
    to_addrs_raw = st.text_input("Recipients (comma-separated)", value=default_to)
    if st.button("Preview Email Draft", disabled=not proceed_allowed):
        to_addrs = [a.strip() for a in to_addrs_raw.split(",") if a.strip()]
        subject, body, eml_path = pipeline.preview_email(meeting_id, to_addrs)
        st.text_input("Subject", value=subject, disabled=True)
        st.text_area("Body", value=body, height=200, disabled=True)
        st.caption(f"Saved as a draft to `{eml_path}` — not sent.")

    st.subheader("Trello")
    if st.button("Preview Trello Cards", disabled=not proceed_allowed):
        payloads = pipeline.preview_all_trello_cards(meeting_id)
        if not payloads:
            st.info("No action items to push.")
        for p in payloads:
            with st.expander(p["name"]):
                st.text(p["desc"])
        st.caption("Logged locally — not pushed to Trello.")

    if st.button("Continue", type="primary"):
        _goto("wizard", 7)


# --- Step 7 ---


def render_archive_management() -> None:
    meeting_id = st.session_state.meeting_id
    st.subheader("This meeting's recordings")
    recordings = db.list_recordings(meeting_id)
    if not recordings:
        st.caption("No archived recording for this meeting (text-sourced meeting).")
    for r in recordings:
        cols = st.columns([3, 2, 1])
        cols[0].write(r["original_filename"] or r["archive_path"])
        cols[1].write(r["created_at"])
        if cols[2].button("Delete", key=f"del_{r['id']}"):
            archive.delete_recording(r["id"])
            st.rerun()

    st.subheader("Bulk cleanup (all meetings)")
    days = st.number_input("Delete recordings older than (days)", min_value=1, value=90)
    if st.button("Preview candidates"):
        st.session_state.bulk_candidates = archive.preview_bulk_delete_older_than(days)

    candidates = st.session_state.get("bulk_candidates", [])
    if candidates:
        for c in candidates:
            st.write(f"- {c['original_filename'] or c['archive_path']} ({c['created_at']})")
        if st.button("Confirm delete", type="primary"):
            archive.bulk_delete_older_than(days)
            st.session_state.bulk_candidates = []
            st.success("Deleted.")
            st.rerun()

    if st.button("Finish — back to Home", type="primary"):
        st.session_state.pop("bulk_candidates", None)
        _goto("home")
