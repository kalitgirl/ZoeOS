# RC38 — generation-specific interruption and abandoned voice recovery

Host-managed voice turns now have a monotonic 600-second advisory
deadline, measured from begin and not extended by state transitions.
The deadline clears on completion or cancellation. It does not
automatically cancel work, release the shared chat reservation or
start another turn. A trusted runtime host can use:

- voice_recovery_due(generation, owner_authorized=True)
- interrupt_voice_turn(generation, resources_stopped=True, owner_authorized=True)
- recover_voice_turn(generation, resources_stopped=True, owner_authorized=True)

The last two operations require the exact active generation and explicit
host confirmation that its capture, playback and provider work have
stopped. Recovery additionally requires the elapsed deadline. This
confirmation is a host contract, not independent proof of termination.
A stale callback cannot release a newer voice reservation or a text
reservation, nor write interrupted dialogue through the completion bridge.
Existing cancel, memory invalidation, and ordinary chat controls are
preserved. No automatic timeout task or new HTTP route is added.
The browser already has an optional acoustic interruption mechanism;
it is unchanged. The host-managed lifecycle is still not connected to
the inspected browser/server voice path. Actual provider cancellation,
automatic barge-in and hardware testing remain outstanding.

## Executed validation

Copied the RC37 focused fixture to /mnt/data/zoe_rc38 and ran:
    python -m unittest discover -s tests -v

40 tests passed, zero failures: 30 existing focused tests and ten
new recovery tests covering deadline boundaries, explicit confirmation,
early interruption, stale generations, owner checks, transition timing,
memory protection, normal completion and reservation ownership.
Actual gate, state, activity and memory bridge modules are exercised
with an injected clock, lightweight runtime fixture and mocked memory.
Exact tested and committed Git blobs:
- zoespeech_turn_state.py: 17bb16c5b5deecd0dbcdf90391befc4cf89bda0f
- voice_turn_lifecycle.py: 92b52332f0aaf0355d168b67895d8e712aeeed0b
- test_voice_recovery.py: 892fa40e772708c28904bef33e08cfe565496f66

Runtime wrapper call sites were committed but not executed in the
focused fixture. Full runtime, hardware and CI validation remain
outstanding. No new paid APIs, dependencies, merge or deployment.
