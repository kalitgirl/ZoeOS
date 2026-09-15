# Stable Artifact Self-Check

ZoeOS can use `scripts/verify_stable_artifact.py` before inspecting or using a stable artifact. The verifier is intentionally local, read-only, stdlib-only, and fail-closed.

Pass example:

```bash
python3 scripts/verify_stable_artifact.py releases/v0.31.1/ZoeOS_v0.31.1_stable_step.json releases/v0.31.1/SHA256SUMS.txt
```

A matching artifact exits `0` and prints `PASS ...`. A digest mismatch exits `1`. Missing, malformed, symlinked, or filename-mismatched inputs exit `2`.

For machine-readable orchestration, add `--json`. ZoeOS should record the verified digest as provenance for the next bounded step. On any failure it should stop use/promotion and retain failure evidence rather than rewriting the artifact or checksum automatically.
