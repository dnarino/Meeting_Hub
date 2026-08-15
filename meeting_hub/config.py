"""Central configuration: paths, thresholds, model constants."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
DB_PATH = DATA_DIR / "meeting_hub.db"
ARCHIVE_DIR = DATA_DIR / "archive"
OUTBOX_DIR = DATA_DIR / "outbox"
TRELLO_LOG_DIR = DATA_DIR / "trello_log"
REPORTS_DIR = DATA_DIR / "reports"

for _dir in (DATA_DIR, ARCHIVE_DIR, OUTBOX_DIR, TRELLO_LOG_DIR, REPORTS_DIR):
    _dir.mkdir(parents=True, exist_ok=True)

TRELLO_LOG_PATH = TRELLO_LOG_DIR / "trello_cards.jsonl"

# --- meeting metadata ---
DEPARTMENTS = ["RRHH", "Sales", "IT", "I+D"]

# --- transcription ---
WHISPER_MODEL_SIZE = "base"  # "small" is a more accurate, slower/heavier alternative
LOW_CONFIDENCE_THRESHOLD = 0.55

# --- summarization ---
# claude-opus-5 per the Claude API skill's default guidance; kept as a single
# named constant so it's a one-line edit for anyone who wants to change it.
ANTHROPIC_MODEL = "claude-opus-5"

FOLLOWUP_KEYWORDS = [
    "let's reconnect",
    "we'll revisit",
    "revisit",
    "check in again",
    "circle back",
    "follow up",
    "touch base",
    "let's regroup",
    "check in",
]

TIME_PHRASE_PATTERN = (
    r"(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday"
    r"|next week|tomorrow|end of week|early next week)"
)

ACTION_ITEM_CUES = [
    "i'll",
    "i will",
    "can you",
    "could you",
    "will you",
    "let's have",
    "please",
    "needs to",
]

DECISION_CUES = [
    "we'll go with",
    "let's not commit",
    "agreed",
    "confirmed",
    "decided",
    "sounds good",
    "works for me",
]
