---
name: evolution
description: Learn from verified ZoeOS outcomes, retain bounded confidence evidence, and propose the next testable improvement without directly modifying the repository.
---

# Zoe Evolution

Use this skill when ZoeOS needs to learn from verified successes and failures, rank bounded improvement candidates, preserve verified outcome evidence across sessions, or prepare the next safe development proposal.

## Operating rules

- Proposals remain advisory evidence only. This skill cannot modify ZoeOS source code, create branches, push, merge, deploy, or promote releases.
- Every candidate must declare deterministic tests and a rollback plan.
- Preserve Zoe's canonical identity, the single-Zoe-avatar rule, owner authorization boundaries, stable validation gates, and destructive-change safeguards.
- Prefer high-benefit, high-confidence, testable, reversible changes while penalizing risk.
- Retain both successful and failed outcomes as learning evidence.
- Persist learning only through the bounded Evolution Journal at `.zoeos_runtime/evolution/evolution-journal.json`; journal persistence is runtime state, not a repository action.
- Accept a success learning record only when validation is explicitly reported as passed. Failures remain failures and lower confidence rather than being rewritten as success.
- Journal records are hash-chained, the complete journal is fingerprinted, exact event replays are idempotent, and corrupt history blocks further learning writes.
- Store metadata-only evidence. Secret-, credential-, token-, password-, and API-key-labelled evidence is rejected.
- Journal confidence is an advisory learning signal. It does not grant execution authority and does not bypass proposal tests, rollback requirements, readiness checks, owner approval, or release validation.
- Any later executor must independently revalidate the current repository state and permissions before acting.

The machine-readable runtime contract and deterministic tests are declared in `manifest.json`.
