# RC35 — voice lifecycle / memory invalidation repair

Runtime voice transition methods now use the same runtime RLock as
memory commands. Successful ordinary memory clear and fact forget
invalidate an active voice generation under that lock, so late
completions cannot reinsert dialogue or close a newer turn.
Failed memory removal does not invalidate the active generation.

Completion checks exact generation and SPEAKING state, excludes
attachment-tainted sessions from recording, and closes valid turns
even when there is no memory store or a handled storage error.
The return value still indicates whether dialogue was recorded, not
whether audio was audibly delivered. Busy completion remains
nonblocking; callers must retry or cancel as appropriate. This is
server-side generation invalidation, not cancellation of audio
already playing or an in-flight provider request.

## Fresh local verification

Ten tests ran and passed with no failures in /mnt/data/zoe_rc35:
    python -m unittest discover -s tests -v

The fixture uses exact Git blobs of TurnState, ConversationActivity,
ConversationMemoryBridge and ActivityBus, a lightweight runtime
namespace, and a mocked memory writer. New tested blobs:
- voice_turn_lifecycle.py: 6c24be6d78ab2b4bb57a72f2eae1d9a8d5e62cb2
- test_voice_turn_lifecycle.py: 2ecf486c32fc86e22794cbc17fa2e266ead31ea7

The full runtime test file was extended with three command-level
regressions; these were not executed in the partial local fixture.
Prior staged RC34 regression directories were unavailable in this
session; earlier aggregate counts were not rerun. No full repository
checkout, full CI, real microphone or native UI test, merge or release
approval is claimed. The inspected initial head dca805aebd9e0c8285c139656af4754b6eeaa091
returned no PR workflow runs. No CI gate weakened and no paid calls
or dependencies added.
