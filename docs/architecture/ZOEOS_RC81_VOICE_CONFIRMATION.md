# RC81 — trusted single-window speech confirmation

Adds opt-in stage_voice_confirmation and confirm_voice_window methods
for trusted runtime hosts. Stage uses RC80 generation-bound local
recognition, keeps at most one staged receipt and a canonical stripped
text snapshot, and invalidates earlier stages. Confirmation requires
exact receipt identity, current LISTENING generation, exact reviewed
text, owner_authorized=True and capture_complete=True. It consumes the
receipt under the runtime lock before advancing to CONFIRMING via the
existing lifecycle. It does not send text, start cognition or record
memory. The existing lifecycle clears stale pending text on begin,
advance and cancel; a stage failure clears only its own token. Empty
text, slash commands and text longer than 4000 stripped characters
are rejected.

This is an opt-in single-window contract, not a multi-window draft
assembler or mandatory gate on the existing trusted advance API.
Hosts must use it consistently and not mix unrelated unbound windows.
Capture completion is a trusted host assertion, not physical proof.
Browser routes and research ASR remain unchanged. Returned receipt
identity is process-local and must not be serialized as authority.
Clearing pending references is not secure erasure of Python memory.

Executed locally with Python 3.13.5:
    python -m unittest discover -s tests -v
13/13 passed in 0.010s (six RC80 regressions and seven RC81 tests).
The selected-source fixture used real TurnState, ConversationActivity,
lifecycle and threading, mocked recognition, activity bus, chat gate
and memory bridge, and the minimal RC80 transcription dependency stub.
Tests cover identity/replay, mutated text, permission, capture assertion,
cancel/restart, state advance, supersession, invalid/failed stages,
threaded cancellation and failed transition. Confirm never calls memory.
Exact tested and committed blobs:
- 2c4928926af97273800d219882e5b1a71636a36a (confirmation)
- 8718a875daad87680069e03e8f565b7231fa6336 (lifecycle)
- 907cdd3f1d53214b193163bf7b025f2e8d1de39d (tests)
Existing activity and RC80 guard copied with matching Git hashes.
Runtime wrappers committed but not executed in the full application.
No model inference, physical cancellation, browser integration,
full suite or hosted CI verified. No paid services, activation or merge.
Next: trusted multi-window assembly and exact reviewed-text binding
through cognition and completed-turn memory; do not treat the current
confirmation result as proof of audible speech or a memory permission.
