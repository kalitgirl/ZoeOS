# ZoeOS Execution Learning

ZoeOS v0.11 adds a persistent learning layer for real skill execution outcomes.

`SkillExecutionReceipt` remains the source of truth for whether a skill was blocked, started, succeeded or failed. `ExecutionLearningLedger` may observe those receipts through the existing advisory execution event hook.

## Stored information

The ledger stores only control/outcome metadata needed for learning:

- execution ID
- skill ID
- blocked/succeeded/failed status
- readiness blockers and warnings
- whether execution started and succeeded
- runtime error class
- receipt timestamps
- sequence and hash-chain metadata

It deliberately does not store prompts, payloads, result-summary contents or runtime error messages.

## Integrity

Every JSONL record includes its sequence number, previous record hash and its own SHA-256 record hash. Reading, summarizing or appending requires the existing chain to verify. Altered or corrupt ledgers therefore fail closed instead of becoming trusted learning input.

## Learning boundary

`learning_signals()` can surface recurring readiness blockers or recurring runtime failure classes to Zoe's planner. These signals are advisory only. They cannot grant permissions, bypass internet/readiness checks, change execution receipts, disable tests, or override release validation.
