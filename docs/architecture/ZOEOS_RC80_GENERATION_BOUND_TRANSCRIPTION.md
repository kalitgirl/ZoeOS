# RC80 — trusted generation-bound local transcription

Adds a trusted runtime method transcribe_voice_window(generation, audio,
owner_authorized=True, vocabulary_context=False, learned_terms=()).
It delegates to the existing local-window transcription route through
voice_turn_transcription.listen_window. Exact integer generation and
LISTENING state are checked under runtime._lock before and after work.
The runtime lock is not held during recognition. Stale successes and
stale failures are rejected with stale_voice_generation (409); missing
trusted owner permission returns owner_session_required (401). A current
success is marked provisional and tagged with its generation. It does
not advance the turn, submit text, or write memory. Consumers must
revalidate at the eventual commit boundary.

The existing HTTP endpoint and browser capture generation are unchanged:
the client generation counter is not the authoritative server turn.
No endpoint is added and no live routing is activated. This is not a
hard cancellation mechanism: work already admitted can finish, and
revocation immediately after result return requires consumer revalidation.

Actual local command in a selected-source fixture:
    python -m unittest discover -s tests -v
6/6 focused tests passed in 0.004s. Real Python threading/RLock and the
exact existing TurnState source, with mocked local recognition and a
minimal transcription dependency containing the existing error class.
Tested invalid owner/generation, current provisional result, state
advance, cancel/restart while another thread recognizes, and current
versus stale failures. Source blobs verified:
- a514ca4c45ab45b7576617937f49e2b8c4ccec10 (guard)
- 78e45336bac84c9c6095d615acfd3d390c4946ab (tests)
- 17bb16c5b5deecd0dbcdf90391befc4cf89bda0f (existing state)
The runtime wrapper was committed, not exercised in a full runtime.
No genuine inference, physical microphone, browser-to-server turn
integration, complete application suite or hosted CI pass claimed.
No paid services used or merge. Next: connect trusted turn ownership
to a complete host lifecycle and validate commit-boundary rechecking
before considering live activation.
