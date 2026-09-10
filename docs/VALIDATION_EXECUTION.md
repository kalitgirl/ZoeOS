# ZoeOS bounded validation execution

v0.32.0 closes the gap between a Safe-Step package naming tests and trusted evidence that those exact tests ran.

The executor first revalidates the Safe-Step package against the independently retained package fingerprint and repository commit. It then reads only `validation_plan.test_paths`. Each path must be a policy-allowed regular Python smoke test under `tests/`, with no symlink in the path. The process invocation is always `[current_python, exact_test_path]` with `shell=False`; proposals, manifests, model output, and test metadata cannot supply a command string or interpreter.

Receipts bind the source revision, Safe-Step fingerprint, candidate artifact SHA-256, execution-policy fingerprint, each test-file SHA-256, exit code, timeout state, and SHA-256 digests of stdout/stderr. Test output itself is not persisted by the receipt. A later verifier fails closed if the receipt is altered, policy/test source drifts, a test timed out, or any test did not exit successfully.

This component intentionally gains only bounded trusted-test execution authority. It cannot edit source, stage/push, merge, or promote a release. Test code is executable code and therefore must already belong to the trusted ZoeOS repository; this runner is not a sandbox for untrusted tests.
