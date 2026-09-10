# ZoeOS Development Session Handoff

Use `DevelopmentSessionStore` only as a persistence and decision-support layer around the existing safe-step workflow. It never grants execution or promotion authority.

## Safe loop

1. Resolve the current verified stable baseline using the existing stable-baseline resolver.
2. Prepare and verify the safe-step package with the existing orchestrator. Create a development session using the baseline's exact revision and fingerprint, the package's canonical `proposal_id` as `candidate_id`, and its independently retained `fingerprint_sha256` as the required `package_fingerprint`.
3. Before reusing saved work after a restart, revalidate the full safe-step package using the existing trusted workflow. Call `resume()` with `expected_base_revision`, `expected_baseline_fingerprint`, and `expected_package_fingerprint` from those independently retained and verified anchors. Do not copy expected values from the saved session. Treat `DevelopmentSessionStale` or any integrity error as a hard stop, not as a repair instruction.
4. Advance phases one step at a time: `preflight -> implementation -> validation -> review -> promotion -> complete`.
5. Run validation outside this component, after implementation and while the session is in `validation`. Record `step="validation"` success only with every check in the manifest's `required_checks` and the tested artifact SHA-256 in one outcome. Only the latest validation-phase attempt may open review; a later failure supersedes earlier success. Record failures with the concrete reason. Failed attempts remain available to `learning_summary()` but never count as success evidence.
6. At `review`, inspect the code, tests, manifest, changelog, artifact hash, and prior failures. Promotion always remains blocked until `approve_review()` is explicitly called; `review_required=False` is rejected. Approval binds the current attempt sequence and requires the latest outcome to be successful. Any subsequent outcome invalidates that approval, even a success. In review, record successful re-review and explicitly approve the new state before advancing. `reject_review(reason)` atomically persists a failed review attempt and the rejection.
7. Use `learning_summary()["next_safe_action"]` as an advisory handoff hint. It can say `continue_current_session`, `repair_failed_step`, `hold_for_review`, or `prepare_next_candidate`. It is not authorization to run commands or merge code.

## Restart rule

Never copy a saved session onto a different baseline and edit its provenance fields. Start a new session instead. The embedded `state_sha256` detects state-file edits, while exact revision, baseline-fingerprint, and package-fingerprint checks prevent a valid old session from silently resuming against new project state.

## Learning rule

Keep failure reasons factual and compact. Store check names and artifact digests, not secrets, prompts containing credentials, environment variables, or source-file contents. Successful checks may guide later planning; failed attempts should bias the next step toward repair or revalidation rather than promotion.

## Persistence and replay contract

Use only `create`, `resume`, `advance_phase`, `record_outcome`, `approve_review`, and `reject_review` to manage sessions. Raw persistence is internal; there is no public `save(state)` API. Editing a returned dictionary never writes it back. A checksum detects accidental edits, not a malicious writer who controls the filesystem or Python process. The trusted workflow must serialize access to a store and supply truthful validation results; this component does not execute tests or authenticate reviewers.

A repeated outcome with identical phase, step, outcome, normalized checks, artifact hash, and reason raises `duplicate_outcome` without changing history, counts, approval, or disk contents. Completed sessions reject all further outcome writes. Earlier PR snapshots missing package binding or attempt-phase evidence fail closed; start a fresh session rather than guessing missing provenance.

Review or promotion evidence naming a different artifact is rejected. Source changes requiring a new artifact after validation require a new session. Phases advance only forward; if new evidence is recorded after entering promotion, its approval is invalidated and a new session is required. A phase named `promotion` is bookkeeping, not authority to promote a build.
