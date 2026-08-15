# Meeting Hub

A local-first meeting assistant: turn an audio recording or a pasted transcript into a reviewed summary, a master report, and preview-only drafts for email and Trello — without ever sending, pushing, or scheduling anything without your explicit confirmation.

Built as a working first version (MVP) of the app described in [`Meeting_Hub_Planning_Prompt.md`](./Meeting_Hub_Planning_Prompt.md), following the approach in [`App_Planning_Guide.md`](./App_Planning_Guide.md).

## What it does

1. **Consent check** — a checklist of attendees confirming who was notified they're being recorded, before anything is generated.
2. **Transcription** — from an uploaded audio file (via local [faster-whisper](https://github.com/SYSTRAN/faster-whisper), no cloud API key required) or a pasted/uploaded text script. Low-confidence audio segments are flagged, never guessed at.
3. **Summarization** — action items and owners first, then key decisions, then a brief narrative. Uses Claude for real summarization if you paste an API key in the UI (session-only, never saved to disk); otherwise falls back to a heuristic summarizer so the app is always usable. Action item owners that are inferred rather than self-declared are flagged for review.
4. **Follow-up detection** — surfaces candidate "let's reconnect" moments from the transcript; you choose whether to approve one as a suggestion. Nothing is ever auto-scheduled.
5. **Attendee list confirmation** — a manual step before distribution, since there's no calendar integration.
6. **Master report & distribution** — exports a Word/PDF report, drafts an email (saved as a local `.eml`, never sent), and previews Trello card payloads (logged locally, never pushed). Every one of these requires its own explicit button click.
7. **Audio archive** — recordings are archived by default after transcription; delete individually or bulk-delete by age, both user-initiated.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate  # or .venv/bin/activate.fish
pip install -r requirements.txt
```

## Run

```bash
streamlit run app.py
```

Open the printed local URL, click **+ New Meeting**, and try it with [`sample_transcript.md`](./sample_transcript.md) or [`sample_transcript_2.md`](./sample_transcript_2.md) as the pasted text script.

## Test

```bash
pytest tests/
```

The suite exercises the whole pipeline (transcription parsing, heuristic summarization, DB persistence, report export, and distribution safety guarantees) against `sample_transcript.md` without needing a Streamlit process or network access.

## Known limitations

- The audio path (faster-whisper) hasn't been exercised against a real meeting recording — only verified structurally with a synthetic tone.
- Claude-based summarization requires pasting your own Anthropic API key into the Step 4 field at runtime; without one, the heuristic fallback is clearly labeled in the UI and report.
- Email and Trello integrations are preview-only by design — see the safety notes in `Meeting_Hub_Planning_Prompt.md`.

## Contributing

Solo project, commits go directly to `main`. Loosely follows `feat:`/`fix:`/`docs:`/`test:`/`chore:` commit prefixes — not enforced by tooling.

## License

[MIT](./LICENSE)
