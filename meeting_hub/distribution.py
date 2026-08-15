"""Draft/preview-only distribution: builds an email `.eml` file and Trello
dry-run card payloads. There is no `smtplib` import anywhere in this module
and no Trello API client — "nothing auto-sends" is a structural property of
the code, not a flag that could be silently flipped.
"""

import json
from email.message import EmailMessage
from pathlib import Path

from meeting_hub import config
from meeting_hub.report import ReportData, engine_label, format_when


def build_email_draft(data: ReportData) -> tuple[str, str]:
    subject = (
        f"Meeting summary: {data.meeting['name']} ({format_when(data.meeting)})"
    )
    lines = [
        f"Summary of {data.meeting['name']} — {format_when(data.meeting)}",
        "",
        "Action items:",
    ]
    for item in data.action_items:
        flag = (
            " (UNCONFIRMED OWNER — verify before assigning)"
            if item["owner_uncertain"]
            else ""
        )
        owner = item["owner"] or "Unassigned"
        lines.append(f"- {item['description']} (Owner: {owner}){flag}")

    lines += ["", "Decisions:"]
    for d in data.decisions:
        lines.append(f"- {d['description']}")

    lines += [
        "",
        f"Narrative ({engine_label(data.meeting['summary_engine'])}):",
        data.meeting["narrative_summary"] or "",
    ]
    return subject, "\n".join(lines)


def _guess_mime(path: Path) -> str:
    if path.suffix == ".pdf":
        return "application/pdf"
    if path.suffix == ".docx":
        return (
            "application/vnd.openxmlformats-officedocument."
            "wordprocessingml.document"
        )
    return "application/octet-stream"


def save_email_eml(
    subject: str,
    body: str,
    to_addrs: list[str],
    attachment_paths: list[Path],
    out_path: Path,
) -> Path:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["To"] = ", ".join(to_addrs) if to_addrs else "(no attendee emails on file)"
    msg["From"] = "meeting-hub@localhost"
    msg.set_content(body)

    for raw_path in attachment_paths:
        path = Path(raw_path)
        if not path.exists():
            continue
        mime = _guess_mime(path)
        maintype, _, subtype = mime.partition("/")
        msg.add_attachment(
            path.read_bytes(),
            maintype=maintype,
            subtype=subtype,
            filename=path.name,
        )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(bytes(msg))
    return out_path


def build_trello_card(action_item: dict, meeting: dict) -> dict:
    owner_note = (
        " (UNCONFIRMED — verify before assigning)"
        if action_item["owner_uncertain"]
        else ""
    )
    owner = action_item["owner"] or "Unassigned"
    return {
        "name": action_item["description"][:200],
        "desc": (
            f"Owner: {owner}{owner_note}\n\n"
            f"Source meeting: {meeting['name']} — {format_when(meeting)}\n\n"
            f"{action_item['source_snippet']}"
        ),
        "labels": [meeting["name"]],
        "idList": "<placeholder — real Trello list ID would go here>",
    }


def push_action_item_to_trello(
    action_item: dict, meeting: dict, dry_run: bool = True
) -> dict:
    if not dry_run:
        raise NotImplementedError(
            "Real Trello API push is not implemented in this MVP"
        )

    payload = build_trello_card(action_item, meeting)
    config.TRELLO_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with config.TRELLO_LOG_PATH.open("a") as f:
        f.write(json.dumps(payload) + "\n")
    return payload


def build_followup_scheduling_suggestion(meeting: dict) -> str:
    topic = meeting.get("followup_topic") or "(no topic captured)"
    time_text = meeting.get("followup_time_text") or "(no specific time mentioned)"
    return (
        f"Follow-up suggested for {meeting['name']}: {topic}\n"
        f"Suggested timing: {time_text}\n"
        "This is a suggestion only — no meeting has been scheduled."
    )
