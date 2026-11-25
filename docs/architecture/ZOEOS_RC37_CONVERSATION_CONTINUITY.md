# RC37 — chronological conversation continuity

Both opted-in text context and the host-managed voice context now use
conversation_history.merge_history to combine bounded live messages with
up to eight recent retained dialogue pairs. The helper accepts at most
the last 96 live messages and 24 saved pairs. Voice uses a 12-message
context; text uses up to 22 historical messages and appends the current
request separately, preserving the model's existing 23-message limit.
The retained pair timestamp is its observation/completion time, not
an exact timestamp for each utterance. The merge orders available
observations chronologically and normalizes the assistant role.

Legacy live messages lack a stored dialogue ID. Duplicate suppression
therefore uses one-to-one matching of adjacent complete user/assistant
pairs with identical text and completion timestamps within two seconds.
Individual utterances are not deduplicated. Distinct repeated pairs
with the same text can be ambiguous within this tolerance, and copies
outside it may remain duplicated. This is best-effort reconciliation,
not exact cross-channel event identity. Future, expired and malformed
timestamps are excluded; saved duplicate IDs are suppressed. No
persistent schema or retention changes. Existing consent and attachment
session exclusions remain; the helper rejects attachment-bearing
history. The new text request is never matched against saved pairs.

## Validation

Fresh local run in /mnt/data/zoe_rc37:
    python -m unittest discover -s tests -v

30 tests passed, zero failures: ten new history tests and the existing
20 focused RC35/36 lifecycle and shared-admission tests. Exact new
tested Git blobs:
- conversation_history.py: 47c476fbc9c2cdf6527970a787914358680d59c1
- test_conversation_history.py: d5625c00d661677c1f52900274b39eecc7711fdf

The local fixture is not a complete repository checkout. The actual
runtime and voice context call sites were updated and two additional
runtime tests committed, but those integration tests were not executed
locally. No live microphone, provider interruption, abandoned-session
timeout or audio playback change. No complete CI validation, release
approval, new paid API, additional dependency, merge or deployment.
