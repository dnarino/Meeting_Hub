"""Plain dataclasses shared across pipeline modules and the UI."""

from dataclasses import dataclass, field


@dataclass
class Attendee:
    name: str
    id: int | None = None
    email: str | None = None
    role_or_org: str | None = None
    consent_notified: bool = False
    included: bool = True


@dataclass
class TranscriptSegment:
    index: int
    text: str
    speaker: str | None = None
    start: float | None = None
    end: float | None = None
    confidence: float = 1.0
    low_confidence: bool = False


@dataclass
class ActionItem:
    description: str
    id: int | None = None
    owner: str | None = None
    owner_uncertain: bool = False
    due_hint: str | None = None
    source_snippet: str = ""
    reviewed: bool = False
    trello_status: str = "not_previewed"


@dataclass
class Decision:
    description: str
    id: int | None = None


@dataclass
class FollowUpCandidate:
    topic: str
    time_text: str | None = None


@dataclass
class FollowUpSuggestion:
    suggested: bool = False
    topic: str | None = None
    time_text: str | None = None
    approved: bool = False
    scheduling_note: str | None = None


@dataclass
class Summary:
    narrative: str
    action_items: list[ActionItem] = field(default_factory=list)
    decisions: list[Decision] = field(default_factory=list)
    followup_candidates: list[FollowUpCandidate] = field(default_factory=list)
    engine: str = "heuristic"  # "claude" | "heuristic"
    warning: str | None = None
