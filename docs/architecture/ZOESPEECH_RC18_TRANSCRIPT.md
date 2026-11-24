# ZoeSpeech RC18 — ordered transcript assembly

Local Whisper recognition uses non-overlapping audio windows. RC18
assembles recognised text by sequence number rather than removing
repeated words based on textual similarity. An exact callback replay
for a previously accepted sequence is ignored; a conflicting replay,
missing/out-of-order window, empty recognised window, invalid sequence
or over-limit text marks the turn review-only. Late lower-sequence
windows are not inserted into the draft. Local callbacks now include
empty results, while cloud final text is delivered as one numbered
segment only after capture drain and commit. Unexpected early or
malformed cloud finals are rejected.

The assembler preserves deliberate repetition and pre-existing user
drafts. It appends recognised segments to the latest draft, not a
stale copy. The existing 4000-character chat bound is enforced
conservatively (one character reserved for a separator), with a maximum
of 256 sequence positions per capture. Over-limit segments are not
appended; the user is notified to review the draft. State is per
capture only. No additional persisted audio, transcript history,
external provider calls or dependency.

Voice-confirmed send still requires the existing opt-in, completed
capture, unchanged initially empty draft, no attachments and terminal
"Zoe send" cue. RC18 adds a clean sequence requirement and requires
the cue to be wholly present in the last recognised window, rather
than assembled across two windows. Browser trusted input revisions
also prevent automatic submission after a user edit even if the
draft is subsequently restored. Prosody context uses the existing
last-window descriptor only for an unedited, review-free turn.
Review-only means structural uncertainty, not an ASR confidence
estimate. No speculative grammatical correction, text deduplication,
new acoustic model, overlapping audio windows or recognition context
prompt is introduced.

## Local validation

Executed Node 22.16.0: 10 new transcript assembly tests passed.
Exact tested Git blobs:
- zoeos_ui/web/zoespeech-transcript.js: 47b9f0f76b9dcc1d88a4f41124a04cea7797e0d7
- tests/zoespeech_transcript.test.js: abbcff2bafd4f4b1a64c5b39f8ecd6f0e48369aa

Combined staged RC17 source subset plus the new module and tests:
125 Python and 45 Node tests passed, 170 total, zero failures/skips.
Run node --test tests/zoespeech_transcript.test.js for the new cases.
The combined subset retains previously documented mocked dependencies
and audio. It does not exercise the changed app.js, HTML script load,
local/cloud live callback wiring, HTTP server or real microphone.
Speech recognition accuracy and sentence-boundary errors remain to
be evaluated with consented real speech. No full CI, deployment or
merge is claimed.
