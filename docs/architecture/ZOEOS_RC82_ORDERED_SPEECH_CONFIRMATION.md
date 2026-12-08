# RC82 — ordered trusted speech confirmation

Extends the existing RC81 confirmation module and reuses the existing
server Transcript assembler rather than introducing a second assembler.
Trusted hosts call stage_next_voice_window(generation, sequence, audio,
owner_authorized=True), starting at sequence 0 and awaiting each result
before sending the next. Existing local-window validation limits each
audio window to four seconds; at most 15 windows (up to 60 seconds of
accepted audio, not a wall-clock deadline) and 4000 assembled characters
are accepted. Whitespace is normalised by the existing assembler and
overlap reconciliation is disabled to preserve intentional repetitions.
Empty or failed recognition, gaps, duplicate or concurrent appends,
and capacity violations invalidate the sequence until the listening
generation ends. Earlier receipts cannot be used to confirm a later
draft. Single-window and sequence staging cannot be mixed.

For confirmation use the latest exact in-process receipt and reviewed
assembled text with capture_complete=True, expected_windows=<actual
number of captured windows>, and owner_authorized=True. The count is a
trusted host assertion, not independent proof all captured audio arrived.
The existing lifecycle clears staged state on cancellation or departure
from LISTENING. Confirmation consumes the receipt and enters CONFIRMING;
it does not submit, start cognition or write memory. Legacy single-window
confirmation remains supported without expected_windows.

Actual local command:
    python -m unittest discover -s tests -v
19/19 passed in 0.016s (13 previous RC80/81 checks plus six RC82 checks).
Real threading and existing Transcript/TurnState/ConversationActivity/
lifecycle sources in a selected-source fixture; recognition, activity
bus, chat gate and memory bridge mocked, minimal transcription stub.
Exact tested source and test blobs match committed versions:
- bfc031cab9a2b2f0af3712734911a82a96c9f5e1
- fd602bcd9c257e46e5b10392ea9a52ff62242854
Existing assembler blob verified cdb9323616368b8ca67ec2896a3b42a6e756e5a4.
Runtime wrapper inspected but not executed in the full application.
No HTTP/browser activation, physical cancellation, actual Whisper
inference, full-suite or hosted CI pass claimed. No paid services,
new dependencies, production deployment or merge. Next: bind the
confirmed text to trusted cognition and completed-turn memory, then
exercise the complete host lifecycle before exposing browser routes.
