"""Master report generation — Word and PDF export.

Low-confidence transcript segments are flagged directly in the exported
transcript appendix, not just in the UI, so "flag in the final report"
survives into the artifact itself.
"""

from dataclasses import dataclass
from pathlib import Path

from docx import Document
from fpdf import FPDF
from fpdf.enums import XPos, YPos

from meeting_hub import db

# fpdf2's core "Helvetica" font is latin-1 only; replace the common "fancy"
# punctuation that a Claude-written narrative or a pasted transcript tends to
# contain, then fall back to '?' for anything else unencodable so export
# never crashes regardless of input content.
_PDF_UNICODE_REPLACEMENTS = {
    "—": "-",
    "–": "-",
    "‘": "'",
    "’": "'",
    "“": '"',
    "”": '"',
    "…": "...",
}


def _pdf_safe(text: str) -> str:
    for src, dst in _PDF_UNICODE_REPLACEMENTS.items():
        text = text.replace(src, dst)
    return text.encode("latin-1", errors="replace").decode("latin-1")


@dataclass
class ReportData:
    meeting: dict
    attendees: list[dict]
    segments: list[dict]
    action_items: list[dict]
    decisions: list[dict]


def build_report_data(meeting_id: int) -> ReportData:
    meeting = db.get_meeting(meeting_id)
    if meeting is None:
        raise ValueError(f"No meeting with id {meeting_id}")
    return ReportData(
        meeting=dict(meeting),
        attendees=[dict(a) for a in db.get_attendees(meeting_id)],
        segments=[dict(s) for s in db.get_transcript_segments(meeting_id)],
        action_items=[dict(i) for i in db.get_action_items(meeting_id)],
        decisions=[dict(d) for d in db.get_decisions(meeting_id)],
    )


def engine_label(engine: str | None) -> str:
    return "AI-generated (Claude)" if engine == "claude" else "Heuristic fallback"


def format_when(meeting: dict) -> str:
    time = meeting.get("meeting_time")
    return f"{meeting['meeting_date']} {time}" if time else meeting["meeting_date"]


def export_docx(data: ReportData, out_path: Path) -> Path:
    doc = Document()
    doc.add_heading(
        f"{data.meeting['name']} — {format_when(data.meeting)}", level=1
    )

    doc.add_heading("Attendees", level=2)
    for a in data.attendees:
        consent = "notified" if a["consent_notified"] else "NOT confirmed notified"
        doc.add_paragraph(f"{a['name']} ({consent})", style="List Bullet")

    doc.add_heading("Action Items", level=2)
    table = doc.add_table(rows=1, cols=3)
    table.style = "Table Grid"
    hdr = table.rows[0].cells
    hdr[0].text, hdr[1].text, hdr[2].text = "Description", "Owner", "Flag"
    for item in data.action_items:
        row = table.add_row().cells
        row[0].text = item["description"]
        row[1].text = item["owner"] or ""
        row[2].text = "[REVIEW OWNER]" if item["owner_uncertain"] else ""

    doc.add_heading("Decisions", level=2)
    for d in data.decisions:
        doc.add_paragraph(d["description"], style="List Bullet")

    doc.add_heading(
        f"Narrative Summary ({engine_label(data.meeting['summary_engine'])})",
        level=2,
    )
    doc.add_paragraph(data.meeting["narrative_summary"] or "")

    doc.add_heading("Transcript", level=2)
    for seg in data.segments:
        prefix = "[LOW CONFIDENCE] " if seg["low_confidence"] else ""
        speaker = f"{seg['speaker']}: " if seg["speaker"] else ""
        doc.add_paragraph(f"{prefix}{speaker}{seg['text']}")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(out_path)
    return out_path


def export_pdf(data: ReportData, out_path: Path) -> Path:
    pdf = FPDF()
    pdf.add_page()

    def line(h: int, text: str) -> None:
        # Explicit new_x/new_y: multi_cell's default leaves the cursor at
        # the right margin, which starves the next full-width call of any
        # room and raises "Not enough horizontal space to render a single
        # character" on the very next call.
        pdf.multi_cell(0, h, _pdf_safe(text), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    def section(title: str) -> None:
        pdf.ln(4)
        pdf.set_font("Helvetica", "B", 13)
        line(8, title)
        pdf.set_font("Helvetica", "", 11)

    pdf.set_font("Helvetica", "B", 16)
    line(10, f"{data.meeting['name']} - {format_when(data.meeting)}")

    section("Attendees")
    for a in data.attendees:
        consent = "notified" if a["consent_notified"] else "NOT confirmed notified"
        line(6, f"- {a['name']} ({consent})")

    section("Action Items")
    for item in data.action_items:
        flag = " [REVIEW OWNER]" if item["owner_uncertain"] else ""
        owner = item["owner"] or "Unassigned"
        line(6, f"- {item['description']} (Owner: {owner}){flag}")

    section("Decisions")
    for d in data.decisions:
        line(6, f"- {d['description']}")

    section(f"Narrative Summary ({engine_label(data.meeting['summary_engine'])})")
    line(6, data.meeting["narrative_summary"] or "")

    section("Transcript")
    for seg in data.segments:
        prefix = "[LOW CONFIDENCE] " if seg["low_confidence"] else ""
        speaker = f"{seg['speaker']}: " if seg["speaker"] else ""
        line(6, f"{prefix}{speaker}{seg['text']}")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(out_path))
    return out_path
