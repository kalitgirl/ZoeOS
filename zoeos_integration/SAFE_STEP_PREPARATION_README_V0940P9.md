# SafeStepPreparation (v0.94.0-p9)

`SafeStepPreparation` is the review-only bridge after `ProjectStateAnchor`. It accepts a previous and current verified project-state envelope **plus independently retained fingerprints for both anchors**, validates those pins before using the envelopes, recomputes the delta itself, classifies the changed surfaces, protects both the stable artifact directory and the exact stable checksum path, and declares the validation evidence a later executor must collect.

The component does **not** run commands, edit source, persist memory, stage or push commits, merge pull requests, deploy builds, or promote releases. Strings in `required_validation` are declarations for a later controlled executor, not commands executed by this module.

## Safe loop

1. Verify the newest stable artifact and create an anchor with `ProjectStateAnchor`.
2. Retain that anchor fingerprint separately from the transferred anchor payload.
3. Create a later anchor with the same stable release binding and retain its fingerprint separately too.
4. Call `prepare_safe_step(previous, current, expected_previous_fingerprint=..., expected_current_fingerprint=...)`.
5. If either transferred anchor no longer matches the independently retained fingerprint, stop. A coherently rewritten envelope is not trusted merely because its internal hash was recomputed.
6. If the stable artifact directory **or the exact stable checksum path** changed, stop and restore immutable release evidence.
7. Otherwise review the recomputed delta and the surface-derived validation list. Any live path inside a `tests` directory, including nested module test trees, is treated as a test surface. Release/source-baseline paths are classified as release evidence first, so archived copies of tests are never mistaken for live executable tests. Added and modified **runnable** tests are explicitly named for focused execution with their repository-declared runner. Changed fixtures, harnesses, requirements, lockfiles, runner configuration, documentation and other support files inside test trees are not executed as programs; they require the owning test suite instead. Removed **runnable** test paths are declared for deletion-specific review confirming replacement or retained coverage, because a removed file cannot be executed. Removed support/dependency/configuration/documentation files stay on the owning-suite route. Repository-declared Python test naming forms such as `tests/http_test_painted_room.py` are treated as runnable even though they do not begin with `test_`. Changed `other_source` modules that fall outside known top-level roots explicitly require their owning compile/test suite, so they cannot disappear into the root-only smoke glob. The full smoke gate remains mandatory.
8. Make at most one bounded candidate change outside this component.
9. Run the declared focused and full regression checks through an authorised executor.
10. Bind the validation receipt to the packet's canonical preparation fingerprint. `fingerprint_sha256` and `outcome_record_template.preparation_fingerprint_sha256` intentionally carry the same value.
11. Require exact-candidate GitHub runtime validation and source snapshot before promotion.

The returned learning hook is `candidate_only`; it intentionally has no persistence authority. This lets ZoeOS prepare evidence for the existing learning-admission path without silently teaching itself from an unverified change.
