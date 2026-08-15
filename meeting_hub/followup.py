"""Detect candidate follow-up-meeting moments. Returns candidates, never a
single answer — picking (or rejecting) among them is a human decision made
in the UI, which is itself an instance of "suggest, never auto-create".
"""

import re

from meeting_hub import config
from meeting_hub.models import FollowUpCandidate, TranscriptSegment

_TIME_RE = re.compile(config.TIME_PHRASE_PATTERN, re.IGNORECASE)


def detect_followup(segments: list[TranscriptSegment]) -> list[FollowUpCandidate]:
    candidates = []
    for idx, seg in enumerate(segments):
        lower = seg.text.lower()
        if not any(kw in lower for kw in config.FOLLOWUP_KEYWORDS):
            continue

        time_match = _TIME_RE.search(seg.text)
        time_text = time_match.group(0) if time_match else None
        if time_text is None and idx + 1 < len(segments):
            next_match = _TIME_RE.search(segments[idx + 1].text)
            if next_match:
                time_text = next_match.group(0)

        candidates.append(FollowUpCandidate(topic=seg.text, time_text=time_text))
    return candidates
