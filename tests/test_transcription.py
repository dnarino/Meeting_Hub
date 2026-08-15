from meeting_hub.transcription import transcribe


def test_text_transcript_never_fabricates_uncertainty(sample_transcript_text):
    segments = transcribe("text", text_input=sample_transcript_text)

    speakers = {s.speaker for s in segments if s.speaker}
    assert speakers == {"Laura", "Diego", "Marta", "Tomás"}
    assert len(segments) >= 15

    # Text input is exact — there's nothing to be uncertain about.
    assert all(s.confidence == 1.0 for s in segments)
    assert all(not s.low_confidence for s in segments)


def test_metadata_header_lines_are_not_treated_as_speakers(sample_transcript_text):
    segments = transcribe("text", text_input=sample_transcript_text)
    speakers = {s.speaker for s in segments if s.speaker}
    assert "Meeting" not in speakers
    assert "Date" not in speakers
    assert "Duration" not in speakers


def test_unlabeled_text_falls_back_to_paragraphs():
    text = "This is just a plain note.\n\nNo speaker labels here at all."
    segments = transcribe("text", text_input=text)
    assert len(segments) == 2
    assert all(s.speaker is None for s in segments)
    assert all(s.confidence == 1.0 for s in segments)
