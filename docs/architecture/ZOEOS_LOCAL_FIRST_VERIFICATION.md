# ZoeOS local-first verification

GitHub is a remote source-code repository, not the build runner or speech inference provider.
The default engineering workflow is:

1. Work on a **local clone** of ZoeOS.
2. Run the local tests and inspect their results.
3. Correct failures locally, then rerun the tests.
4. Commit verified changes and push the source to GitHub.
5. Keep draft pull requests unmerged until all required local and platform tests pass.

From the repository root on macOS or Linux, with Python 3 and Node.js installed:

```sh
bash scripts/verify_zoevoicegen_local.sh
```

This script uses Python's standard unittest runner and Node's built-in test runner.
It does not require a GitHub Actions runner, hosted CI minutes, an AI inference API,
or a cloud subscription. It writes timestamped logs, worktree status, commit ID
and SHA-256 checksums inside the local Git metadata directory at
`git rev-parse --git-path zoe-local-verification`. It exits nonzero when
either test suite fails. No test logs are automatically uploaded.

The script checks the ZoeVoiceGen Python contracts and the selected-voice
browser controller tests. It is **not** a replacement for the complete macOS
Xcode/Swift build, browser visual review, real MFA acoustic model validation,
or a genuine Zoe voice-quality assessment. Those remain separate local gates.

GitHub Actions workflow files may remain in the repository as optional checks.
An Actions failure before job steps, including a runner/billing restriction,
must be reported separately from a test failure. The local test results are
authoritative only for the exact source revision and environment tested.

## Mac quick start

```sh
git clone https://github.com/kalitgirl/ZoeOS.git
cd ZoeOS
git fetch origin
git switch feature/zoevoicegen-v13-real-engine-smoke-20261116
bash scripts/verify_zoevoicegen_local.sh
```

For an existing local checkout, skip clone and use `git fetch origin`.
Do not overwrite local edits. If the branch is only remote, create a tracking
branch using `git switch --track origin/feature/zoevoicegen-v13-real-engine-smoke-20261116`.

Do not interpret an unexecuted test script, a GitHub commit or a mock MFA test
as proof of working real-time lip sync. Facial rig activation remains disabled.
