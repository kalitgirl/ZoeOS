# SafeStepEvidenceRecorder

`SafeStepEvidenceRecorder` is a local, standard-library-only learning hook for the ZoeOS safe build loop. It validates exactly one new success or failure record against bounded contiguous learning memory and emits a deterministic **candidate** memory update for review.

It does not write project files, run repository commands, use the network, stage or push changes, merge branches, deploy builds, persist memory, or promote releases. Sequence numbers are recorder-owned, duplicate evidence IDs are rejected, malformed or over-capacity memory fails closed, and success/failure evidence is retained without being reinterpreted.

The intended loop is: verify the exact build outcome, construct one evidence record, run the recorder, review the candidate memory update, and only then let the existing safe-step planner consume an approved memory snapshot. A failed outcome remains a failed outcome, allowing the planner to block unsafe successor preparation instead of learning past it.
