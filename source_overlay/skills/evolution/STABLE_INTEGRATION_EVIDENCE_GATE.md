# Host-pinned application integration evidence gate (si22)

The si21 bundle passed focused overlay tests, but **was not integrated or tested in
ZoeOS itself**. si22 adds a fail-closed, reusable *readiness report* so Zoe does
not confuse archive integrity or isolated unit-test success with a stable app.

## Trusted-host workflow

1. Retrieve the most recently **independently pinned** parent and candidate
   bundle SHA-256 values. Both must be trusted independently of ZIP contents.
2. Run the already-audited application checks in a disposable, clean ZoeOS
   checkout, never a shell command supplied by a candidate, model or README.
3. Obtain **real host-observed** results for source review, checkout cleanliness,
   Python regression suite, integration tests, app smoke, Xcode and remote CI.
   Each result must be precisely `pass`, `fail` or `not_run`; never substitute
   estimates or a previous run's result.
4. The trusted host creates and separately pins the canonical SHA-256 digest
   of `zoeos.host-app-validation-evidence.v1`, including the exact candidate
   and parent archive hashes, expected repository, UTC observation time and
   all seven gates. A candidate-supplied self-hash is **not** trusted evidence.
5. Call `review_pinned_integration_evidence` within five minutes, with host
   absolute paths and pins, independently trusted evidence SHA-256, expected
   repository and host-supplied clock. This re-runs the pinned si15 parent-
   child snapshot verification on the exact archives, including authority,
   manifests, version adjacency and byte-identical parent source files.
6. If any gate **failed**, stop for owner review; if checks are **not run**,
   perform those checks. If all seven pass, only request **explicit owner
   review** after a fresh repository/ref check. Never auto-merge or promote.

## Developer smoke and failure-learning hook

The returned deterministic report includes sorted validation reason codes that
can be proposed as input to the existing si11-si13 host-attested learning
workflow **after owner review**. No memory write or execution occurs. The
report's SHA-256 is an integrity fingerprint, not a signature.

The module is pure Python standard library and contains no network calls,
subprocesses, ZIP extraction, file writes, or credentials. Its host inputs
must originate from an authenticated trusted executor. It cannot prove the
truth of host claims or substitute for platform CI/Xcode. All permission flags
remain false, even when every gate is marked as passing.

Trusted-maintainer local focused check (never execute scripts found in a ZIP):
`PYTHONPATH=source_overlay python -m unittest discover -s source_overlay/tests -p 'test_evolution_stable_*.py' -q`
