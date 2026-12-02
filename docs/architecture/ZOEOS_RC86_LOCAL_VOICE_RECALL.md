# RC86 — explicit local voice cognition and optional recall

The existing cognitive session now admits an exact LocalGGUFTransport
instance in local_voice_only mode. No default provider changes: a trusted
host must explicitly construct and select this transport using RC85's
local weights, pinned digest and chat format. The built-in fallback
remains available without history or recalled context. External
transports are rejected in local voice mode. The selected transport
reference is captured for generation. Local-only mode blocks skill
execution, skips attachment resolution and uses canonical identity
instructions without invoking skill-health/learning context hooks.

Trusted runtime respond_confirmed_voice(generation, owner_authorized=True,
recall=True) optionally uses the existing build_voice_context function.
Recall defaults to false and requires exact GGUF transport, existing
memory_model_context opt-in and no attachment context. History is
bounded to 12 text-only rows of at most 4000 characters each, plus the
existing bounded recall and working-memory context pipeline; the GGUF
transport retains its own input limits. Invalid history is omitted.
Revocation before publication discards a reply using recalled context.
This is not hard cancellation or erasure of already-consumed context.
A successful local GGUF reply is eligible for existing completed-turn
memory processing, not automatic retention or promotion. No memory
write occurs merely from response generation.

Executed in /mnt/data/rc86:
    python -m unittest discover -s tests -v
43/43 passed in 0.075s (30 RC80–84, eight RC85 and five RC86 tests).
Selected-source fixture uses actual lifecycle, confirmation, assembly,
reply binding and GGUF transport with mock ASR, cognitive session,
memory retrieval/storage, llama_cpp and minimal transport/ASR stubs.
Tests include explicit recall, privacy gating, text-only history,
bound reply completion and permission revocation. Verified tested
and committed blobs:
- 64a0599ae30a1e198535df6ef6f0fdba8a20d606
- 30675bf036c5e3f2eb84244eba18affed975cc18
- 8378035588fb9829cfe0bdd9f0abde4cb4679985

The modified full cognitive session and runtime wrapper were committed
but not executed in this fixture. Actual GGUF inference, real memory
retrieval, full session integration, model token budgeting, learned
personality/style, audio playback, live browser routes, and hosted CI
remain unverified. No paid service used, model downloaded, mandatory
dependency added, production activation or merge. Next: run the actual
cognitive session using the local model on a supported host and verify
the full dialogue lifecycle, rather than count more simulated model
tests as inference.
