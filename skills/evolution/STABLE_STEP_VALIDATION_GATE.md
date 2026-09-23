# Stable-Step Validation Gate

`StableStepValidationGate` is the bridge between ZoeOS's verified stable-step handoff and a future trusted validation executor.

It is intentionally **planning-only**. It never runs a command, edits source, changes learning state, calls Git, approves a change, merges, deploys, or promotes a release.

## Flow

1. Ask `StableStepOrchestrator` for the current stable-step handoff.
2. Require that handoff to pass `verify_current()`.
3. Parse each declared validation requirement without using a shell.
4. Admit only narrow Python test shapes:
   - `python tests/smoke_test_*.py`
   - `python -m unittest ...` with a bounded unittest option set.
5. Keep the repository-wide smoke sweep and exact packaged GitHub checks as external evidence gates.
6. Emit a deterministic validation plan with every step `pending`, `executed: false`, and `execution_allowed_here: false`.
7. Fingerprint the complete plan and require exact replay against current stable state.

## Fail-closed rules

The gate rejects shell metacharacters, inline Python (`python -c`), unknown runners, unknown command shapes, altered handoffs, stale control state, malformed requirements, oversized plans, and modified plan fingerprints.

A green plan is **not** evidence that tests ran. It is only a bounded recipe that a separately trusted owner-session executor may later consume.

## Next safe integration

A later owner-session host may execute only the emitted `trusted_python_*` argv arrays through an existing bounded executor. It should never pass the original artifact strings to a shell. Each local result and each external GitHub gate must return an evidence receipt bound to the exact `plan_fingerprint`; only a complete verified receipt set may feed the existing Evolution learning pipeline.
