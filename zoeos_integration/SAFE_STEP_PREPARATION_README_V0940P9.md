# SafeStepPreparation (v0.94.0-p9)

`SafeStepPreparation` is the review-only bridge after `ProjectStateAnchor`. It accepts a previous and current verified project-state envelope, validates both, recomputes the delta itself, classifies the changed surfaces, protects the checksum-bound stable release directory, and declares the validation evidence a later executor must collect.

The component does **not** run commands, edit source, persist memory, stage or push commits, merge pull requests, deploy builds, or promote releases. Strings in `required_validation` are declarations for a later controlled executor, not commands executed by this module.

## Safe loop

1. Verify the newest stable artifact and create an anchor with `ProjectStateAnchor`.
2. Create a later anchor with the same stable release binding.
3. Call `prepare_safe_step(previous, current)`.
4. If stable history changed, stop and restore immutable release evidence.
5. Otherwise review the recomputed delta and the surface-derived validation list.
6. Make at most one bounded candidate change outside this component.
7. Run the declared focused and full regression checks through an authorised executor.
8. Bind the validation receipt to the exact candidate state before admitting success/failure learning.
9. Require exact-candidate GitHub runtime validation and source snapshot before promotion.

The returned learning hook is `candidate_only`; it intentionally has no persistence authority. This lets ZoeOS prepare evidence for the existing learning-admission path without silently teaching itself from an unverified change.
