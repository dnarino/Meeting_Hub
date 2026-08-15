"""Action items + owners first, then decisions, then narrative — with
follow-up suggestion detection. Uses Claude via `client.messages.parse` for
real summarization when an API key is available; falls back to a heuristic
summarizer so the pipeline always runs end to end with no credentials.

Action item owners are flagged for review before anything is pushed or
emailed: both the Claude path and the heuristic path set `owner_uncertain`.
`Summary.engine` always reflects which path actually ran — never claim
"AI-generated" if it silently fell back.
"""

import re

from pydantic import BaseModel

from meeting_hub import config, followup
from meeting_hub.models import ActionItem, Decision, Summary, TranscriptSegment

_ADDRESSED_RE = re.compile(r"\b([A-Z][a-zA-Z]+),\s+(?:can|could|will) you\b")
_SELF_CUES = ("i'll", "i will")


class ClaudeActionItem(BaseModel):
    description: str
    owner: str | None
    owner_uncertain: bool
    due_hint: str | None


class ClaudeSummary(BaseModel):
    narrative: str
    action_items: list[ClaudeActionItem]
    decisions: list[str]
    followup_suggested: bool
    followup_topic: str | None
    followup_time_text: str | None


def _build_prompt(meeting_name: str, meeting_date: str, segments: list[TranscriptSegment]) -> str:
    transcript = "\n".join(
        f"{s.speaker or 'Unknown'}: {s.text}" for s in segments
    )
    return f"""You are summarizing the meeting "{meeting_name}" ({meeting_date}).

Transcript:
{transcript}

Extract, in priority order:
1. Action items with owners. For each, set owner_uncertain=true if the owner
   is inferred or addressed-to rather than explicitly self-declared by that
   person (e.g. "Diego, can you..." is uncertain; "I'll do it" said by Diego
   is not).
2. Key decisions made.
3. A brief narrative summary of context.

Also detect whether anyone expressed intent to have a follow-up meeting
(e.g. "let's reconnect", "we'll revisit this", "check in again"). Do not
imply a meeting was actually scheduled — only that one was suggested."""


def _summarize_heuristic(segments: list[TranscriptSegment]) -> tuple[list[ActionItem], list[Decision], str]:
    action_items: list[ActionItem] = []
    decisions: list[Decision] = []

    for seg in segments:
        lower = seg.text.lower()

        if any(cue in lower for cue in config.ACTION_ITEM_CUES):
            owner = None
            owner_uncertain = True

            if seg.speaker and any(cue in lower for cue in _SELF_CUES):
                owner = seg.speaker
                owner_uncertain = False
            else:
                addressed = _ADDRESSED_RE.search(seg.text)
                if addressed:
                    owner = addressed.group(1)
                else:
                    owner = "Unclear — review transcript"

            action_items.append(
                ActionItem(
                    description=seg.text,
                    owner=owner,
                    owner_uncertain=owner_uncertain,
                    source_snippet=seg.text,
                )
            )

        if any(cue in lower for cue in config.DECISION_CUES):
            decisions.append(Decision(description=seg.text))

    narrative = (
        "Heuristic summary — review the full transcript for context. "
        + " ".join(s.text for s in segments[:3])
    )
    return action_items, decisions, narrative


def summarize(
    meeting_name: str,
    meeting_date: str,
    segments: list[TranscriptSegment],
    api_key: str | None,
) -> Summary:
    followup_candidates = followup.detect_followup(segments)

    if api_key:
        try:
            import anthropic

            client = anthropic.Anthropic(api_key=api_key)
            response = client.messages.parse(
                model=config.ANTHROPIC_MODEL,
                max_tokens=4096,
                messages=[
                    {
                        "role": "user",
                        "content": _build_prompt(meeting_name, meeting_date, segments),
                    }
                ],
                output_format=ClaudeSummary,
            )
            parsed = response.parsed_output
            action_items = [
                ActionItem(
                    description=item.description,
                    owner=item.owner,
                    owner_uncertain=item.owner_uncertain,
                    due_hint=item.due_hint,
                    source_snippet=item.description,
                )
                for item in parsed.action_items
            ]
            decisions = [Decision(description=d) for d in parsed.decisions]
            return Summary(
                narrative=parsed.narrative,
                action_items=action_items,
                decisions=decisions,
                followup_candidates=followup_candidates,
                engine="claude",
            )
        except Exception as exc:  # noqa: BLE001 — deliberate fallback boundary
            action_items, decisions, narrative = _summarize_heuristic(segments)
            return Summary(
                narrative=narrative,
                action_items=action_items,
                decisions=decisions,
                followup_candidates=followup_candidates,
                engine="heuristic",
                warning=f"Claude summarization failed, used heuristic fallback: {exc}",
            )

    action_items, decisions, narrative = _summarize_heuristic(segments)
    return Summary(
        narrative=narrative,
        action_items=action_items,
        decisions=decisions,
        followup_candidates=followup_candidates,
        engine="heuristic",
    )
