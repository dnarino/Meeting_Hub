"""All Streamlit rendering lives here — one function per wizard step.
`app.py` is a thin router; every actual pipeline call goes through
`meeting_hub.pipeline`, which is also what the test suite exercises.
"""

import datetime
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

SUBSTEP_NAMES = {1: "Meeting Details", 2: "Input Type", 3: "Attendees"}

_DEPARTMENT_COLORS = {
    "RRHH": "violet",
    "Sales": "green",
    "IT": "blue",
    "I+D": "orange",
}


def _goto(page: str, step: int | None = None) -> None:
    st.session_state.page = page
    if step is not None:
        st.session_state.step = step
    st.rerun()


def _reset_wizard_state() -> None:
    for key in (
        "meeting_id",
        "source_type",
        "audio_path",
        "text_input",
        "summary",
        "substep",
        "new_name",
        "new_date",
        "new_time",
        "new_department",
        "new_source_type",
        "new_text",
        "new_audio_bytes",
        "new_audio_filename",
        "attendee_rows",
        "next_attendee_row_id",
    ):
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


def _group_meetings_by_day(meetings: list) -> list[tuple[str, list]]:
    by_day: dict[str, list] = {}
    for m in meetings:
        by_day.setdefault(m["meeting_date"], []).append(m)
    for day_meetings in by_day.values():
        day_meetings.sort(
            key=lambda m: (m["meeting_time"] is None, m["meeting_time"] or "")
        )
    return sorted(by_day.items(), key=lambda pair: pair[0], reverse=True)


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

    selected_departments = st.pills(
        "Filter by department",
        config.DEPARTMENTS,
        selection_mode="multi",
        default=config.DEPARTMENTS,
    ) or []

    for day, day_meetings in _group_meetings_by_day(meetings):
        visible = [
            m
            for m in day_meetings
            if not m["department"] or m["department"] in selected_departments
        ]
        if not visible:
            continue

        st.markdown(f"#### {day}")
        for m in visible:
            cols = st.columns([1, 3, 2, 2, 1])
            cols[0].write(m["meeting_time"] or "—")
            cols[1].write(f"**{m['name']}**")
            with cols[2]:
                if m["department"]:
                    st.badge(
                        m["department"],
                        color=_DEPARTMENT_COLORS.get(m["department"], "gray"),
                    )
            cols[3].write(m["status"])
            if cols[4].button("Open", key=f"open_{m['id']}"):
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
    substep = st.session_state.get("substep", 1)
    st.session_state.substep = substep
    st.caption(f"Sub-step {substep}/3 — {SUBSTEP_NAMES[substep]}")
    {
        1: _render_upload_details,
        2: _render_upload_input,
        3: _render_upload_attendees,
    }[substep]()


def _render_upload_details() -> None:
    name = st.text_input("Meeting name", value=st.session_state.get("new_name", ""))
    date = st.date_input(
        "Meeting date", value=st.session_state.get("new_date") or datetime.date.today()
    )
    time = st.time_input(
        "Meeting time", value=st.session_state.get("new_time") or datetime.time(9, 0)
    )
    current_dept = st.session_state.get("new_department")
    dept_index = (
        config.DEPARTMENTS.index(current_dept) if current_dept in config.DEPARTMENTS else 0
    )
    department = st.selectbox("Department / Subject", config.DEPARTMENTS, index=dept_index)

    if st.button("Next →", type="primary"):
        if not name.strip():
            st.error("Meeting name is required.")
            return
        st.session_state.new_name = name.strip()
        st.session_state.new_date = date
        st.session_state.new_time = time
        st.session_state.new_department = department
        st.session_state.substep = 2
        st.rerun()


def _render_upload_input() -> None:
    options = ["Text script", "Audio file"]
    index = 1 if st.session_state.get("new_source_type") == "audio" else 0
    source_type = st.radio("Input type", options, index=index, horizontal=True)

    if source_type == "Audio file":
        uploaded = st.file_uploader(
            "Upload a meeting recording",
            type=["wav", "mp3", "m4a", "ogg", "flac", "webm"],
            key="new_audio_uploader",
        )
        if uploaded is not None:
            st.session_state.new_audio_bytes = uploaded.getvalue()
            st.session_state.new_audio_filename = uploaded.name
        elif st.session_state.get("new_audio_filename"):
            st.caption(f"Previously selected: {st.session_state.new_audio_filename}")
    else:
        text_value = st.text_area(
            "Paste a transcript or script",
            value=st.session_state.get("new_text", ""),
            height=250,
            placeholder="**Speaker Name:** what they said\n**Other Speaker:** ...",
        )
        st.session_state.new_text = text_value

    col_back, col_next = st.columns(2)
    if col_back.button("← Back"):
        st.session_state.substep = 1
        st.rerun()

    if col_next.button("Next →", type="primary"):
        internal_source_type = "audio" if source_type == "Audio file" else "text"
        if internal_source_type == "audio" and not st.session_state.get("new_audio_bytes"):
            st.error("Please upload an audio file.")
            return
        if internal_source_type == "text" and not (
            st.session_state.get("new_text") or ""
        ).strip():
            st.error("Please paste a transcript.")
            return
        st.session_state.new_source_type = internal_source_type
        st.session_state.substep = 3
        st.rerun()


def _consent_script_text(name: str, date, time) -> str:
    when = f"{date.isoformat()} at {time.strftime('%H:%M')}" if date and time else "today"
    return (
        f'Before we begin "{name}" ({when}), I want to note for the record: '
        "this meeting is being recorded via Meeting Hub for internal note-taking, "
        "transcription, and summary purposes. The recording may be transcribed "
        "and summarized using AI. If you have any objection to being recorded, "
        "please raise it now. By remaining on this call, you confirm you've been "
        "notified.\n\n"
        "[Placeholder wording for MVP testing only — not reviewed legal language.]"
    )


def _render_upload_attendees() -> None:
    if "attendee_rows" not in st.session_state:
        st.session_state.attendee_rows = [{"row_id": 0, "name": "", "email": ""}]
        st.session_state.next_attendee_row_id = 1

    with st.expander("📜 Consent script to read aloud", expanded=True):
        st.caption(
            "Fictional placeholder wording for this MVP — not reviewed legal "
            "language. Replace with your organization's actual consent script "
            "before real use."
        )
        st.text_area(
            "Script",
            value=_consent_script_text(
                st.session_state.get("new_name", "this meeting"),
                st.session_state.get("new_date"),
                st.session_state.get("new_time"),
            ),
            height=150,
            disabled=True,
            label_visibility="collapsed",
        )

    st.subheader("Attendees")
    for row in st.session_state.attendee_rows:
        c1, c2, c3 = st.columns([3, 3, 1])
        row["name"] = c1.text_input(
            "Name", value=row["name"], key=f"att_name_{row['row_id']}"
        )
        row["email"] = c2.text_input(
            "Email (optional)", value=row["email"], key=f"att_email_{row['row_id']}"
        )
        with c3:
            st.write("")
            if st.button("🗑", key=f"att_del_{row['row_id']}"):
                st.session_state.attendee_rows = [
                    r
                    for r in st.session_state.attendee_rows
                    if r["row_id"] != row["row_id"]
                ]
                st.rerun()

    if st.button("+ Add attendee"):
        st.session_state.attendee_rows.append(
            {"row_id": st.session_state.next_attendee_row_id, "name": "", "email": ""}
        )
        st.session_state.next_attendee_row_id += 1
        st.rerun()

    col_back, col_submit = st.columns(2)
    if col_back.button("← Back"):
        st.session_state.substep = 2
        st.rerun()

    if col_submit.button("Start Meeting", type="primary"):
        attendees_raw = [
            {"name": r["name"].strip(), "email": (r["email"].strip() or None)}
            for r in st.session_state.attendee_rows
            if r["name"].strip()
        ]
        if not attendees_raw:
            st.error("At least one attendee is required.")
            return

        source_type = st.session_state.get("new_source_type", "text")
        if source_type == "audio" and not st.session_state.get("new_audio_bytes"):
            st.error("Please go back and upload an audio file.")
            return
        if source_type == "text" and not (st.session_state.get("new_text") or "").strip():
            st.error("Please go back and paste a transcript.")
            return

        meeting_date = st.session_state["new_date"]
        meeting_time = st.session_state.get("new_time")
        meeting_id = pipeline.start_meeting(
            st.session_state["new_name"],
            meeting_date.isoformat(),
            source_type,
            attendees_raw,
            meeting_time=meeting_time.strftime("%H:%M") if meeting_time else None,
            department=st.session_state.get("new_department"),
        )
        st.session_state.meeting_id = meeting_id
        st.session_state.source_type = source_type

        if source_type == "audio":
            audio_bytes = st.session_state["new_audio_bytes"]
            filename = st.session_state.get("new_audio_filename") or "recording.wav"
            suffix = Path(filename).suffix or ".wav"
            fd, tmp_path = tempfile.mkstemp(suffix=suffix)
            with open(fd, "wb") as f:
                f.write(audio_bytes)
            st.session_state.audio_path = tmp_path
        else:
            st.session_state.text_input = st.session_state["new_text"]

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
