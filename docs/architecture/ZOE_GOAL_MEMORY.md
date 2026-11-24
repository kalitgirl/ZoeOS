# ZoeSpeech RC10 / ZoeMemory — persistent objective management

The existing opt-in, owner-only conversation memory now contains an
objective graph. Explicit ChatBox commands are handled locally before
model or skill execution. The graph is persisted through the existing
private atomic JSON writer; a failed save restores the previous
in-memory goal state. Objective titles use the existing heuristic
secret filter. Objectives are retained until removed or memory is
cleared; they do not expire with ordinary conversation turns.

Example commands (illustrative; no objectives are seeded automatically):

```
/goal add rig 5 - Finish and validate Zoe's rig
/goal add animation 4 rig Validate character animation
/goal add voice 3 - Test local voice synthesis
/goal list
/goal next
/goal priority voice 5
/goal done rig CONFIRM
/goal cancel voice CONFIRM
/goal remove voice CONFIRM
```

Up to 64 objectives, priorities 1 through 5 (5 highest), and up to eight
existing dependencies per objective. Multiple dependencies use comma-
separated IDs without spaces. Each node is an objective or milestone;
the dependency DAG represents prerequisites. Open nodes with incomplete
prerequisites wait. The next-step view returns up to five dependency-
ready objectives by descending priority, creation time and ID. Ready
for review is not runtime preflight, approval or execution readiness.
Completion is explicitly owner-reported, not independently verified.
Cancelled prerequisites do not unlock dependent work. Removal is blocked
while any objective references the node. Cycles and malformed graph
records fail closed. Priority is not inherited by prerequisites in this
version; dependencies are fixed at creation. To change dependencies,
remove dependent records first and recreate as needed.

The interface requires ZOEOS_CONVERSATION_MEMORY=1 and an owner session.
It rejects attached inputs, does not send command results to the voice
synthesis bridge, and does not forward this goal graph to a model.
The existing /memory clear CONFIRM also clears objectives.
No background work, automatic execution, model-generated goal creation,
or claim of verified task completion is introduced.

## Validation

Executed locally: 9 isolated unittest cases passed, zero failures.
Exact tested Git blobs confirmed:
- goal_memory.py: a4228804bcbf7341fd6007d4d57545ba0557917e
- test_goal_memory.py: df6d21886e123558354fea5e3884fd94ef9902ce

Run: python -m unittest discover -s tests -p test_goal_memory.py -v

Tests exercise the objective policy and a mock title filter, not the full
memory persistence, actual secret filter, HTTP authorization, browser UI,
or live model. Those integration tests and repository CI remain pending.
No paid API or dependency added. No production deployment.
