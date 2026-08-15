"""Audio archival and deletion.

Archiving after a successful audio-sourced transcription happens
automatically (default-on, no click required). The only two ways a
recording is ever removed are `delete_recording` and
`bulk_delete_older_than`, and both are only ever called from an explicit
button click in the UI — bulk delete previews the candidate list first.
"""

import shutil
from pathlib import Path

from meeting_hub import config, db


def archive_recording(meeting_id: int, source_path: str, original_filename: str) -> str:
    source = Path(source_path)
    dest_name = f"{meeting_id}_{source.stat().st_mtime_ns}_{original_filename}"
    dest = config.ARCHIVE_DIR / dest_name
    shutil.copy2(source, dest)
    db.create_recording(meeting_id, original_filename, str(dest), dest.stat().st_size)
    return str(dest)


def delete_recording(recording_id: int) -> None:
    row = db.get_recording(recording_id)
    if row is None:
        return
    path = Path(row["archive_path"])
    if path.exists():
        path.unlink()
    db.delete_recording_row(recording_id)


def preview_bulk_delete_older_than(days: int) -> list[dict]:
    return [dict(r) for r in db.list_recordings_older_than(days)]


def bulk_delete_older_than(days: int) -> list[tuple[int, str]]:
    deleted = []
    for row in db.list_recordings_older_than(days):
        deleted.append((row["id"], row["original_filename"] or ""))
        delete_recording(row["id"])
    return deleted
