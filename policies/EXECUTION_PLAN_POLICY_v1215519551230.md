# Execution Plan Policy v1.21.5.5.19.55.12.30

Build execution plans only from a fingerprint-valid, blocker-free selected-candidate binding. Preserve the exact bound snapshot, branch, HEAD, changed files, tests, rollback, and learned rules. The generated plan is descriptive and non-mutating: it may describe what a later trusted executor should do, but it must not execute commands, modify the repository, use the network, push, merge, release, or promote anything itself.
