from docx import Document
from pypdf import PdfReader

from meeting_hub import db, report


def _make_meeting_with_low_confidence_segment(meeting_time: str | None = None) -> int:
    meeting_id = db.create_meeting(
        "Report Test", "2026-08-12", "audio", meeting_time=meeting_time
    )
    db.add_attendees(meeting_id, [{"name": "Alice", "email": "alice@example.com"}])
    db.save_transcript_segments(
        meeting_id,
        [
            {
                "index": 0,
                "speaker": None,
                "start": 0.0,
                "end": 2.0,
                "text": "mumbled unclear audio",
                "confidence": 0.2,
                "low_confidence": True,
            }
        ],
    )
    db.save_action_items(
        meeting_id,
        [
            {
                "description": "Follow up with vendor",
                "owner": "Unclear — review transcript",
                "owner_uncertain": True,
                "due_hint": None,
                "source_snippet": "mumbled unclear audio",
            }
        ],
    )
    db.save_decisions(meeting_id, ["Proceed with vendor A"])
    db.update_meeting_fields(
        meeting_id,
        narrative_summary="A short heuristic narrative.",
        summary_engine="heuristic",
    )
    return meeting_id


def test_docx_export_flags_low_confidence_in_the_artifact(tmp_path):
    meeting_id = _make_meeting_with_low_confidence_segment()
    data = report.build_report_data(meeting_id)
    out_path = report.export_docx(data, tmp_path / "report.docx")

    assert out_path.exists()
    assert out_path.stat().st_size > 0

    doc = Document(out_path)
    full_text = "\n".join(p.text for p in doc.paragraphs)
    assert "[LOW CONFIDENCE]" in full_text
    assert "Report Test" in full_text


def test_pdf_export_flags_low_confidence_in_the_artifact(tmp_path):
    meeting_id = _make_meeting_with_low_confidence_segment()
    data = report.build_report_data(meeting_id)
    out_path = report.export_pdf(data, tmp_path / "report.pdf")

    assert out_path.exists()
    assert out_path.stat().st_size > 0

    reader = PdfReader(str(out_path))
    full_text = "\n".join(page.extract_text() or "" for page in reader.pages)
    assert "LOW CONFIDENCE" in full_text


def test_format_when_falls_back_to_date_only_when_no_time():
    assert report.format_when({"meeting_date": "2026-08-12", "meeting_time": None}) == (
        "2026-08-12"
    )
    assert (
        report.format_when({"meeting_date": "2026-08-12", "meeting_time": "14:00"})
        == "2026-08-12 14:00"
    )


def test_docx_and_pdf_headings_include_meeting_time_when_set(tmp_path):
    meeting_id = _make_meeting_with_low_confidence_segment(meeting_time="14:00")
    data = report.build_report_data(meeting_id)

    docx_path = report.export_docx(data, tmp_path / "report.docx")
    docx_text = "\n".join(p.text for p in Document(docx_path).paragraphs)
    assert "14:00" in docx_text

    pdf_path = report.export_pdf(data, tmp_path / "report.pdf")
    reader = PdfReader(str(pdf_path))
    pdf_text = "\n".join(page.extract_text() or "" for page in reader.pages)
    assert "14:00" in pdf_text
