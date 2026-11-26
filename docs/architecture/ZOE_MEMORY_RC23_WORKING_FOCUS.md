# ZoeMemory RC23 — working focus and continuation

The runtime now has a session-local working memory of up to eight
explicit owner-selected topic bookmarks. A bookmark holds a short
title and one owner-authored checkpoint, each bounded to 240
characters. It does not duplicate durable notes, task execution
receipts or dialogue history. IDs use lowercase ASCII letters,
digits, underscore or hyphen. The existing memory secret filter
is heuristic, not a comprehensive credential detector.

Enable local conversation memory and use the existing owner-only
ChatBox commands (no attachments):
- /memory focus start rig Validate rig
- /memory focus note Check eyelash deformation
- /memory focus start voice Test voice
- /memory focus note Measure playback delay
- /memory focus resume rig
- /memory focus pause
- /memory focus list
- /memory focus forget rig CONFIRM
- /memory focus clear CONFIRM

One bookmark is selected at a time. Creating, resuming or updating a
bookmark sets a 24-hour expiry measured with a monotonic clock;
reading and pausing do not refresh it. Bookmarks are not persisted
and disappear when the runtime restarts. Successful ordinary memory
forget or clear also clears all bookmarks, conservatively avoiding
retention of forgotten information. A focus-only forget does not
delete corresponding durable notes or dialogue.

Only exact short continuation requests (next, continue, carry on,
go on, resume, with optional terminal punctuation) use the selected
bookmark. When the existing memory-model-context setting permits
it, and there is no attachment context, the topic title is used for
ordinary memory retrieval. A bounded, revalidated bookmark is passed
to the configured cognitive provider as historical data, not a system
instruction. The original user request remains unchanged for skill
routing, and the bookmark never invokes a skill or grants permission.
The underlying rolling dialogue is still shared; this is topic
selection and retrieval guidance, not isolated conversation threads.
Changing or removing a bookmark affects later requests, not context
already sent to a provider. No automatic topic inference, task status
changes, autonomous execution or new permanent memory is introduced.

## Executed local validation

In /mnt/data/zoe_rc23, the selected staged RC22 subset plus the new
module and tests passed 179 Python and 45 Node tests (224 total),
zero failures/skips. Ten new tests exercise switching and resuming,
exact continuation matching, expiry, capacity, removal, detached
context and credential filtering. Exact Git blobs:
- working_memory.py: d6e516c96cda3f560fc1105b9006b75cff56bae2
- test_working_memory.py: fafbcfce946cf3fe96b6df405983a861e739d760

Run python -m unittest discover -s tests -p test_working_memory.py -v
for the focused cases. The full staged run is not a complete checkout;
previous mocks and synthetic audio remain. Runtime command dispatch,
actual model responses, browser and full CI are not tested by this
fixture. No new paid API or dependency, deployment or merge.
