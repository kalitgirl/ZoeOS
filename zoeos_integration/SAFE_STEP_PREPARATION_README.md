# Safe-step preparation: unpublished advisory component

`safe_step_preparation.py` preserves the useful routing from retired PR #330.
It is an unpublished component, not a replacement for the published Evolution
p9 release or the hardened anchor-bound planner. No release number is allocated.

## Evidence and receipt checking

`prepare_safe_step(previous_snapshot, current_snapshot,
expected_previous_fingerprint=..., expected_current_fingerprint=...)` validates
both envelopes against independently retained anchor fingerprints, derives the
path delta, protects the selected stable artifact/checksum and declares validation.
The retained fingerprints must come from trusted earlier observations, not simply
be copied from newly received untrusted envelopes.

For a transferred **complete** packet, call
`recompute_preparation_fingerprint(packet)`. It requires a mapping receipt template
and both canonical lowercase 64-hex fingerprint references. The receipt reference,
top-level reference and recomputed canonical payload hash must all be equal.
Missing fields, malformed references, unequal references, equal-but-wrong references
and changed payload bytes raise `SafeStepPreparationError`. The checker does not
mutate the packet. Only internal construction hashes an unsealed payload before
installing the two self-references; this is not a transfer-verification mode.

A self-consistent hash is not authenticity. A caller must still compare the returned
hash with independently retained preparation evidence and revalidate the underlying
anchor/state contract at its own trusted boundary. Rehashing an attacker-chosen packet
does not make it trusted. This utility does not validate a success receipt or admit
learning, and adds no handoff or execution authority.

## Delta fingerprints

A packet's embedded `delta.fingerprint_sha256` hashes exactly the other members of
that reduced delta: `added`, `removed`, `modified` and `change_count`, using sorted
keys, compact JSON, UTF-8 and `allow_nan=False`.

The anchor-bound planner's **blocked** envelope likewise seals its reduced delta
and separately retains `source_delta_fingerprint_sha256`, a reference to the full
`diff_project_states()` result, including its anchor/commit/metadata bindings. Do
not attempt to verify this source reference by hashing only the reduced delta.
The planner's **ready** scalar `delta_fingerprint_sha256` continues to reference
the full anchored result; its semantics are unchanged.

## Validation routing and authority

Live nested tests remain test surfaces. Runnable tests require their declared
runner; test-support files, including deletions and `.test.js.snap`/`.spec.ts.map`
artifacts, require the owning suite. Removed runnable tests require replacement or
retained-coverage review. Release/source-baseline paths retain priority.

Documentation detection recognises actual Markdown/reStructuredText/AsciiDoc
suffixes, exact extensionless README/CHANGELOG names and named README/CHANGELOG
`.txt` files. Executable files named `readme_generator.py` or `CHANGELOG.py`,
`docs/conf.py`, and dependency/build text such as `requirements.txt` or
`CMakeLists.txt` outside a known source/test root require explicit owning validation.
Other unknown file types remain conservatively routed to their owning suite.

A preparation status of `ready_for_review_only_preparation` is advisory, including
when it describes ordinary changed paths. It must not replace the anchor planner's
existing drift-blocked result, fresh scan, scan ceilings, exact candidate/authority
checks or gate bound. Protected selected stable history remains blocked. Learning
remains `candidate_only`; all execution, edit, persistence, push, merge and promotion
flags remain false. No workflow commands are run by the component itself.

## Validation commands

The runtime workflow explicitly executes the first command. It does not match the
older `smoke_test_v*.py` loop, so relying on that glob would silently skip it.

```sh
python tests/smoke_test_pr330_retirement_regressions.py
PYTHONPATH=. python tests/smoke_test_v0940p9_safe_step_preparation.py
PYTHONPATH=. python tests/smoke_test_v0940p9_removed_test_validation.py
PYTHONPATH=. python tests/smoke_test_v0940p9_validation_routing_regressions.py
python tests/smoke_test_v0940_anchor_bound_planner.py
python tests/smoke_test_v0940_anchor_bound_planner_contract.py
```

The first command bootstraps its own import paths and collects only its own test
class. Fixtures are imported as modules, not as extra discoverable test suites.
The full versioned regression sweep and published release-integrity checks remain
mandatory before merge. A green CI run is not proof that an independent review ran.
