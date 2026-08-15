from meeting_hub import followup
from meeting_hub.summarization import summarize
from meeting_hub.transcription import transcribe


def _segments(sample_transcript_text):
    return transcribe("text", text_input=sample_transcript_text)


def test_heuristic_finds_action_items_with_owners(sample_transcript_text):
    summary = summarize(
        "Q3 Website Redesign", "2026-08-12", _segments(sample_transcript_text), None
    )
    assert summary.engine == "heuristic"
    assert summary.warning is None

    descriptions = " ".join(a.description for a in summary.action_items)
    assert "banner" in descriptions.lower()
    assert "cutover date" in descriptions.lower()

    # Diego self-declares "I'll have our designer, Ana, update the banner" —
    # that's not an uncertain owner.
    diego_self_declared = [
        a for a in summary.action_items if a.owner == "Diego" and not a.owner_uncertain
    ]
    assert diego_self_declared


def test_heuristic_flags_addressed_owners_as_uncertain(sample_transcript_text):
    summary = summarize(
        "Q3 Website Redesign", "2026-08-12", _segments(sample_transcript_text), None
    )
    # "Diego, can you confirm the cutover date with Tomás by end of week?"
    cutover_items = [
        a for a in summary.action_items if "cutover date" in a.description.lower()
    ]
    assert cutover_items
    assert all(a.owner_uncertain for a in cutover_items)


def test_followup_detects_checkin_candidate_with_a_time(sample_transcript_text):
    segments = _segments(sample_transcript_text)
    candidates = followup.detect_followup(segments)
    assert candidates
    checkin = [c for c in candidates if "check in again" in c.topic.lower()]
    assert checkin
    assert checkin[0].time_text is not None


def test_summarize_with_no_api_key_never_claims_ai_generated(sample_transcript_text):
    summary = summarize(
        "Q3 Website Redesign", "2026-08-12", _segments(sample_transcript_text), None
    )
    assert summary.engine != "claude"
