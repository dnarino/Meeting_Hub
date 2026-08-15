from pathlib import Path

import pytest

from meeting_hub import config, db

SAMPLE_TRANSCRIPT_PATH = Path(__file__).resolve().parent / "fixtures" / "sample_transcript.md"


@pytest.fixture(autouse=True)
def isolated_data_dir(tmp_path, monkeypatch):
    """Redirect every config path into a per-test tmp_path and init a fresh DB."""
    data_dir = tmp_path / "data"
    archive_dir = data_dir / "archive"
    outbox_dir = data_dir / "outbox"
    trello_log_dir = data_dir / "trello_log"
    reports_dir = data_dir / "reports"
    for d in (data_dir, archive_dir, outbox_dir, trello_log_dir, reports_dir):
        d.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(config, "DATA_DIR", data_dir)
    monkeypatch.setattr(config, "DB_PATH", data_dir / "meeting_hub.db")
    monkeypatch.setattr(config, "ARCHIVE_DIR", archive_dir)
    monkeypatch.setattr(config, "OUTBOX_DIR", outbox_dir)
    monkeypatch.setattr(config, "TRELLO_LOG_DIR", trello_log_dir)
    monkeypatch.setattr(config, "REPORTS_DIR", reports_dir)
    monkeypatch.setattr(
        config, "TRELLO_LOG_PATH", trello_log_dir / "trello_cards.jsonl"
    )

    db.init_db()
    yield


@pytest.fixture
def sample_transcript_text() -> str:
    return SAMPLE_TRANSCRIPT_PATH.read_text()
