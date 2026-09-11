# ZoeCode Preview and Approved Execution Architecture

ZoeCode translates a natural-language coding request into a bounded, reviewable change preview:

1. prompt to structured specification
2. declared repository-file context
3. structured change plan
4. proposed complete text-file contents
5. host-computed unified diffs
6. trusted-test preview and safety report
7. explicit user approval for the exact hash-bound preview
8. disposable staging-copy validation
9. commit of only the approved files, with a host-authored receipt

Each concern is registered as a separate ZoeOS skill directory. `coding_workflow` is the ChatBox coordinator; the other coding skills remain individually discoverable and testable.

## v1.0 authority boundary

The model-facing coordinator is still preview-only. It cannot write, rename, or delete repository files; run project commands; execute tests; follow symlinks; inspect undeclared files; or handle binary edits. It rejects protected secret paths and secret-like content found by a best-effort scanner before context is sent. The model proposes text, while the host validates paths and computes the diff.

`ApprovedCodingExecutor` is a separate trusted-host boundary. After the visible diff is explicitly approved, it issues a ten-minute single-use HMAC approval bound to the complete preview. It revalidates every base hash, copies the repository into a bounded disposable stage, applies only approved UTF-8 creates or updates there, and runs only tests selected from `TRUSTED_EXECUTION_TEST_REGISTRY.json`. Tests use an argv array, `shell=False`, a finite timeout, and bounded captured output. The active repository is rechecked before commit; partial commit failures restore prior bytes.

The loopback-only `POST /api/coding/apply` endpoint accepts only the active owner session, an allowed local origin, `confirm: true`, and a live single-claim proposal held in bounded memory. The UI asks for confirmation after displaying the host-generated diff. Approval is created only inside the server and the per-process HMAC key is never exposed. Each claimed outcome is recorded in a hash-chained ledger containing hashes and test metadata, never prompts, source, diffs, output, or raw paths. The staging runner is not claimed to be an operating-system sandbox, so the execution test registry remains deliberately narrow.

## Chat usage

Use `/code` followed by the request, or state a clear code action and coding target. For example:

```text
/code add validation to the project manifest loader and propose tests
```

When the local model is unavailable, the coding skill is reported as unhealthy. Zoe does not fabricate a preview.

## Structured generation

The coordinator requests JSON constrained by a stage-specific schema. It treats model output as untrusted input, validates repository-relative paths, limits file counts and sizes, and regenerates diffs on the host. A model response never grants itself execution authority.
