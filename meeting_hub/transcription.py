"""Two paths to a transcript: real audio (faster-whisper) or a pasted/uploaded
text script. Both funnel into the same TranscriptSegment shape.

Low transcription confidence is flagged, never guessed at: audio segments get
a real confidence score derived from the model's own log-probabilities; text
segments are exact text, so they are never flagged as uncertain.
"""

import math
import re
from functools import lru_cache

from meeting_hub import config
from meeting_hub.models import TranscriptSegment

_BOLD_SPEAKER_RE = re.compile(r"^\*\*([^*:]+):\*\*\s*(.+)$")
_PLAIN_SPEAKER_RE = re.compile(r"^([A-Za-z][\w .'-]{0,40}):\s+(.+)$")

# Common transcript-header field names that look like "**Speaker:** text" but
# are metadata, not dialogue — e.g. "**Meeting:** Q3 Website Redesign".
_METADATA_LABELS = {
    "meeting",
    "date",
    "duration",
    "attendees",
    "attendee",
    "location",
    "time",
    "subject",
    "topic",
    "recorded",
}


@lru_cache(maxsize=1)
def _get_whisper_model():
    from faster_whisper import WhisperModel

    return WhisperModel(
        config.WHISPER_MODEL_SIZE, device="cpu", compute_type="int8"
    )


def _segment_confidence(avg_logprob: float, no_speech_prob: float) -> float:
    raw = math.exp(avg_logprob) * (1 - no_speech_prob)
    return max(0.0, min(1.0, raw))


def _transcribe_audio(audio_path: str) -> list[TranscriptSegment]:
    model = _get_whisper_model()
    segments, _info = model.transcribe(audio_path)
    result = []
    for idx, seg in enumerate(segments):
        confidence = _segment_confidence(seg.avg_logprob, seg.no_speech_prob)
        result.append(
            TranscriptSegment(
                index=idx,
                text=seg.text.strip(),
                speaker=None,  # faster-whisper does not diarize
                start=seg.start,
                end=seg.end,
                confidence=confidence,
                low_confidence=confidence < config.LOW_CONFIDENCE_THRESHOLD,
            )
        )
    return result


def _parse_text_transcript(text: str) -> list[TranscriptSegment]:
    lines = [line for line in text.splitlines() if line.strip()]
    matches = []
    for line in lines:
        m = _BOLD_SPEAKER_RE.match(line.strip()) or _PLAIN_SPEAKER_RE.match(
            line.strip()
        )
        if m and m.group(1).strip().lower() not in _METADATA_LABELS:
            matches.append((m.group(1).strip(), m.group(2).strip()))

    if lines and len(matches) / len(lines) >= 0.3:
        return [
            TranscriptSegment(
                index=idx,
                speaker=speaker,
                text=segment_text,
                confidence=1.0,
                low_confidence=False,
            )
            for idx, (speaker, segment_text) in enumerate(matches)
        ]

    # No speaker labels detected — treat as unlabeled paragraphs.
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    if not paragraphs:
        paragraphs = [text.strip()] if text.strip() else []
    return [
        TranscriptSegment(
            index=idx, speaker=None, text=p, confidence=1.0, low_confidence=False
        )
        for idx, p in enumerate(paragraphs)
    ]


def transcribe(
    source_type: str,
    audio_path: str | None = None,
    text_input: str | None = None,
) -> list[TranscriptSegment]:
    if source_type == "audio":
        if not audio_path:
            raise ValueError("audio_path is required when source_type='audio'")
        return _transcribe_audio(audio_path)
    if source_type == "text":
        if text_input is None:
            raise ValueError("text_input is required when source_type='text'")
        return _parse_text_transcript(text_input)
    raise ValueError(f"Unknown source_type: {source_type!r}")
