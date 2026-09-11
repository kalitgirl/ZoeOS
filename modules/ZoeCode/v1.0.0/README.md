# ZoeCode v1.0

ZoeCode is ZoeOS's API-key-free, local-first vibe-coding module. It converts a
natural-language request into a bounded repository-aware proposal, renders a
host-generated diff, and can apply the exact reviewed proposal only through a
separate owner-controlled executor.

## Safety boundary

- The model has no file-write or process authority.
- Full proposal content lives only in bounded, expiring memory until claimed.
- Approval is short-lived, single-use, and cryptographically bound to the
  reviewed proposal.
- Only registered argv tests run, with `shell=False`, in a disposable staging
  copy before any commit.
- Repository drift blocks application and commit failures are rolled back.
- Receipts form a SHA-256 hash chain without storing prompts, source, diffs,
  raw test output, secrets, or unhashed paths.
- Delete, rename, arbitrary commands, automatic training, and automatic
  self-rewrite are unsupported.

## Integration

The stable ZoeOS mainline currently keeps versioned modules under `modules/`.
Use `modules/ZoeCode/CURRENT.json` to resolve this release. The existing visual
shell must add its own authenticated, loopback-only owner-confirmation bridge;
the module intentionally does not weaken or replace the host server.

## Validate

From `modules/ZoeCode/v1.0.0`:

```bash
python tests/smoke_test_v0610_approved_execution.py
python tests/smoke_test_v1000_coding_receipts.py
node --check web/zoecode-preview.js
```

This release provides the coding-agent workflow, not model weights. Performance
parity with Codex or superiority over other local models remains unestablished
until reproducible benchmark evidence exists.
