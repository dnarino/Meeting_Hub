# Meeting Hub — App Planning Prompt

*MVP planning document — prepared for handoff to app-building tool*

---

## Final Planning Prompt

> I want to build an app called **Meeting Hub** that takes an audio recording of a meeting (from mixed sources — phone recorder, Zoom/Meet/Teams recording, or other devices) and does the following:

### 1. Consent check
Before processing, show a checklist of attendees where the person managing the app checks off who was notified they're being recorded. If any attendee is left unconfirmed, warn before generating any output meant to be shared externally.

### 2. Transcription
Transcribe the audio. Flag any low-confidence or unclear segments in the final report rather than guessing at content.

### 3. Summarization
Summarize with action items and owners as the top priority, followed by key decisions and a brief narrative context. Flag any action item owner that may be misheard or uncertain for review.

### 4. Follow-up meeting detection
Detect follow-up meeting intent (e.g., "let's reconnect," "we'll revisit this") and suggest — but never auto-create — a follow-up meeting with a topic and rough time, pending approval.

### 5. Attendee list confirmation
Confirm the attendee list before sending anything, since the app has no calendar data — only audio.

### 6. Master report and distribution
Produce a master report exportable as Word/PDF, and:
- Email the report to the confirmed attendee list
- Push each action item to Trello as an individual card, with the source meeting's name/date included so it stays traceable
- If a follow-up meeting was approved, provide a scheduling suggestion to act on

### 7. Audio file handling (user-controlled archive)
Archive the audio file after processing by default. Provide the option to delete an individual recording at any time, plus a bulk-cleanup action (e.g., "delete all recordings older than X days").

**Nothing should auto-send, auto-push, or auto-schedule without explicit confirmation at each output step.**

**Goal:** This will help stop manually re-typing notes, chasing action items, and scheduling follow-ups after every meeting — one recording in, everything handled from there.

---

## Key Rules (from plan review)

- Low transcription confidence is flagged, never guessed at.
- Action item owners are flagged for review before anything is pushed or emailed — nothing auto-sends without confirmation.
- Recording consent is checked via an attendee checklist before processing; unconfirmed attendees trigger a warning.
- Follow-up meetings are only ever suggested, never auto-scheduled.
- The attendee list for email export is confirmed manually, since the app has no calendar integration in the MVP.
- Trello cards are created one per action item, each labeled with the source meeting's name/date for traceability.
- Audio files are archived by default (user-controlled); individual or bulk deletion is available on demand.

---

## Notes for Later Iterations

- No automatic audio expiry — storage will grow unless manually cleaned up. Fine for MVP; revisit if scaling.
- Calendar integration could later automate attendee list confirmation and follow-up scheduling.

---

**Next step:** Take this prompt into your app-building tool. Expect a working first version, not a finished product — test with a real meeting recording and note anything that doesn't work as needed. That list is where debugging starts.
