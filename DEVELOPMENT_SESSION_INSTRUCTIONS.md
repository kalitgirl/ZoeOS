# ZoeOS Development Session Handoff

Use `DevelopmentSessionStore` only as a persistence and decision-support layer around the existing safe-step workflow. It never grants execution or promotion authority.

## Safe loop

1. Resolve the current verified stable baseline using the existing stable-baseline resolver.
2. Create a development session using that baseline's exact repository revision and an independently verified SHA-256 fingerprint.
3. Before reusing saved work after a restart, call `resume()` with the freshly resolved revision and fingerprint. Treat `DevelopmentSessionStale` or any integrity error as a hard stop, not as a repair instruction.
4. Advance phases one step at a time: `preflight -> implementation -> validation -> review -> promotion -> complete`.
5. Run validation outside this component. Record successful validation only with non-empty check names and the tested artifact SHA-256. Record failures with the concrete reason. Failed attempts remain available to `learning_summary()` but never count as success evidence.
6. At `review`, inspect the code, tests, manifest, changelog, artifact hash, and prior failures. Promotion remains blocked until `approve_review()` is explicitly called.
7. Use `learning_summary()["next_safe_action"]` as an advisory handoff hint. It can say `continue_current_session`, `repair_failed_step`, `hold_for_review`, or `prepare_next_candidate`. It is not authorization to run commands or merge code.

## Restart rule

Never copy a saved session onto a different baseline and edit its provenance fields. Start a new session instead. The embedded `state_sha256` detects state-file edits, while exact revision and baseline-fingerprint checks prevent a valid old session from silently resuming against new project state.

## Learning rule

Keep failure reasons factual and compact. Store check names and artifact digests, not secrets, prompts containing credentials, environment variables, or source-file contents. Successful checks may guide later planning; failed attempts should bias the next step toward repair or revalidation rather than promotion.
