# Host-owned stable outcome replay ledger (si12)

si11 authenticates a host outcome with HMAC, but replay of a genuine envelope
was still possible. This *optional host utility* adds durable SQLite
consume-once semantics. No ZoeOS model, chat, or service endpoint gets access to
it, and si11 APIs remain unchanged.

## Trusted-host integration

1. Keep a 32+ byte signing key in the host secret manager; never embed it in
   source, a release artifact, a model prompt, a response, or SQLite.
2. Obtain the genuine outcome from an authenticated `StableOutcomeRecorder`
   channel. Allocate a unique attempt ID *on the trusted host*, not from a plan.
3. Provision a private persistent directory with appropriate filesystem access
   permissions. Use a trusted **absolute** `pathlib.Path` for the ledger file.
   Do not place it in the repository, a user-upload folder, or temporary storage.
4. Build a `StableHostOutcomeAttestation(checkpoint_runner, host_secret)` and
   `StableHostReplayLedger(gate, db_path)`. Generate the si11 host attestation
   through `gate.seal(...)` only for the real trusted recorder output.
5. Consume once using `ledger.consume(checkpoint, outcome, attestation,
   expected_attempt_id=host_attempt_id)`. This rechecks the live stable state,
   HMAC, checkpoint, outcome, and attempt binding before a SQLite transaction.
   The attempt is committed before any verified reconciliation is returned.
6. On `host_attempt_already_consumed`, never run a second learning or promotion
   action. Do not retry by assigning a new ID to the same event. Treat a
   `host_ledger_storage_failed` as a stop, not permission to fall back to an
   in-memory set. Failure outcomes also consume attempt IDs.
7. Store only the verdict as verified evidence for an owner-reviewed next plan.
   No autonomous source edit, learning write, command execution or release
   promotion is conferred by this ledger.

SQLite uses `BEGIN IMMEDIATE`, a unique attempt primary key, parameterized SQL
and full-synchronous commit. A local user who can delete/restore the host DB or
its journal can undo replay history; protect the directory and backups. This is
not cross-machine consensus, and does not validate the truth of external test
results. The host must still enforce fresh inspection and owner approval.

Smoke/regression: `PYTHONPATH=. python -m unittest discover -s tests -p
 'test_evolution_stable*.py' -v`, run only by a trusted developer/CI job. Never
execute a command field from Zoe's generated plan.
