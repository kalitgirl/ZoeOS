# Safe-Step Evidence Receipt Verifier — v0.94.0-p5

A local, standard-library-only verification boundary for p4 recorder receipts.
It reconstructs the entire receipt from retained memory and evidence, checks two
independently retained fingerprints, and compares canonical JSON bytes. It never
writes memory, runs commands, uses the network, approves changes, or publishes.

## Trust boundary

The caller must retain the input-memory fingerprint and recorder-receipt
fingerprint independently before handing the receipt to another process. Do not
copy both anchors out of the suspect receipt at verification time. A trusted,
checksum-bound manifest can retain anchors; an arbitrary supplied manifest cannot
establish trust. SHA-256 integrity is not authentication or proof that a claimed
build ran. A verified failed outcome remains a failure requiring review.

The memory anchor uses p4's canonical normalized memory, not the raw JSON file
hash. The receipt anchor is p4's `fingerprint_sha256` (the fingerprint field itself
is excluded by the recorder). These are different from source/artifact checksums.

## Reusable handoff

1. Verify the stable publication contract and exact baseline artifact checksum.
2. Inspect actual validation results; retain successful and failed outcomes.
3. Use `build_candidate_update(memory, evidence)` in the unchanged p4 recorder.
4. Retain its two fingerprints outside the transferred receipt's trust boundary.
5. Call `verify_candidate_update(memory, evidence, receipt, **retained_anchors)`.
6. On rejection, retain the deterministic rejection report for review. Never repair
   the receipt, advance the memory sequence, or retry with newly trusted anchors.
7. On verified success, review the candidate before any separate persistence step.
   On verified failure, preserve failure and let the existing planner block.

The Python API raises `EvidenceReceiptVerificationError` on invalid input. Its
successful report is `verified_candidate_transition`, not build approval. The
manifest records a replayable, actually observed p4 CI outcome and its anchors.
The p5 memory snapshot appends that outcome without rewriting the six old records.
The p5 publication snapshot ends at predecessor p4; it deliberately avoids a
self-referential release hash and is not an automatically advancing stable pointer.

## CLI

Run from an inspected ZoeOS checkout. The request on standard input must contain
exactly `memory`, `evidence`, and `receipt`, all as JSON objects. Supply independently
retained lowercase SHA-256 anchors using:

```text
python -m zoeos_integration.safe_step_evidence_receipt_verifier \
  --expected-memory-sha256 <retained-memory-fingerprint> \
  --expected-receipt-sha256 <retained-receipt-fingerprint>
```

The CLI reads at most 2 MiB plus one rejection-detection byte, writes one JSON
report to stdout, and exits 0 for intact transitions or 2 for rejection. Argument
usage errors use argparse's normal stderr/exit-2 behavior. There are no input-file
paths, shell hooks, external dependencies, or hidden persistence operations.
Unknown input fields, coercible non-string text, non-integer sequences, malformed
UTF-8/JSON, duplicate keys, nonfinite numbers, oversized requests, changed history,
altered learning instructions, and altered authority flags are rejected. Valid
p4 whitespace trimming and rule deduplication remain deterministic.

## Regression coverage

`tests/smoke_test_v0940p5_evidence_receipt_verifier.py` exercises valid and failed
receipts, tampering, independent pins, canonical types, input bounds, and the CLI.
`tests/smoke_test_v0940p5_release_integrity.py` checks release hashes, immutable p4
lineage, actual p4-evidence replay, and success/failure handoff to the existing
planner. The synthetic failure in that test is never stored as a real build event.
