---
name: evolution
description: Learn from verified ZoeOS outcomes and propose the next bounded, testable improvement without directly modifying the repository.
---

# Zoe Evolution

Use this skill when ZoeOS needs to learn from verified successes and failures, rank bounded improvement candidates, or prepare the next safe development proposal.

## Operating rules

- Proposals are advisory evidence only. This skill cannot modify code, create branches, push, merge, or promote releases.
- Every candidate must declare deterministic tests and a rollback plan.
- Preserve Zoe's canonical identity, the single-Zoe-avatar rule, owner authorization boundaries, stable validation gates, and destructive-change safeguards.
- Prefer high-benefit, high-confidence, testable, reversible changes while penalizing risk.
- Retain both successful and failed outcomes as learning evidence.
- Any later executor must independently revalidate the current repository state and permissions before acting.

The machine-readable runtime contract and deterministic tests are in `manifest.json`.
