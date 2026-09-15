import hashlib
import json
import tempfile
from pathlib import Path

from zoeos_integration.stable_baseline import (
    StableBaselineResolutionError,
    resolve_verified_stable_baseline,
)


def write_stable(
    root: Path,
    version: str,
    predecessor: str | None = None,
    reconciled: list[dict[str, str]] | None = None,
) -> str:
    release = root / "releases" / f"v{version}"
    release.mkdir(parents=True, exist_ok=True)
    artifact = release / f"ZoeOS_v{version}_stable_step.json"
    payload = {"schema": "zoeos.stable-step.v1", "version": version, "name": "fixture"}
    if predecessor is not None:
        payload["stable_lineage_predecessor"] = predecessor
    if reconciled is not None:
        payload["stable_lineage_reconciled_candidates"] = reconciled
    artifact.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
    (release / "SHA256SUMS.txt").write_text(
        f"{digest}  {artifact.name}\n", encoding="utf-8"
    )
    return digest


# Exact digest reconciliation allows a later package to integrate an out-of-order
# verified stable candidate without rewriting that historical artifact.
root = Path(tempfile.mkdtemp())
root_digest = write_stable(root, "1.0.0")
parallel_digest = write_stable(root, "1.1.0", "1.0.0")
write_stable(
    root,
    "1.2.0",
    "1.0.0",
    [{"version": "1.1.0", "artifact_sha256": parallel_digest}],
)
resolved_a = resolve_verified_stable_baseline(root)
resolved_b = resolve_verified_stable_baseline(root)
assert resolved_a == resolved_b
assert [item["version"] for item in resolved_a["stable_lineage"]["chain"]] == ["1.2.0", "1.0.0"]
assert resolved_a["stable_lineage"]["chain"][0]["stable_lineage_reconciled_candidates"] == [
    {"version": "1.1.0", "artifact_sha256": parallel_digest}
]
assert resolved_a["stable_lineage"]["reconciled_parallel_candidates"] == [
    {
        "reconciled_by": "1.2.0",
        "predecessor": "1.0.0",
        "version": "1.1.0",
        "artifact_sha256": parallel_digest,
    }
]
assert resolved_a["stable_lineage"]["chain"][1]["artifact_sha256"] == root_digest

# Existing fail-closed no-skip behavior is preserved when reconciliation is absent.
undeclared = Path(tempfile.mkdtemp())
write_stable(undeclared, "2.0.0")
write_stable(undeclared, "2.1.0", "2.0.0")
write_stable(undeclared, "2.2.0", "2.0.0")
try:
    resolve_verified_stable_baseline(undeclared)
    raise AssertionError("undeclared skipped candidate must still fail closed")
except StableBaselineResolutionError as exc:
    assert str(exc) == "stable_lineage_skips_verified_candidate:2.2.0:2.0.0:2.1.0"

# A declared digest must match the independently verified candidate bytes.
wrong_digest = Path(tempfile.mkdtemp())
write_stable(wrong_digest, "3.0.0")
real_parallel = write_stable(wrong_digest, "3.1.0", "3.0.0")
assert real_parallel != "0" * 64
write_stable(
    wrong_digest,
    "3.2.0",
    "3.0.0",
    [{"version": "3.1.0", "artifact_sha256": "0" * 64}],
)
try:
    resolve_verified_stable_baseline(wrong_digest)
    raise AssertionError("wrong reconciliation digest must fail closed")
except StableBaselineResolutionError as exc:
    assert str(exc) == "stable_lineage_reconciled_candidate_digest_mismatch:3.1.0"

# Reconciliation entries cannot be used as a generic exception list.
not_intervening = Path(tempfile.mkdtemp())
old_digest = write_stable(not_intervening, "4.0.0")
write_stable(not_intervening, "4.1.0", "4.0.0")
write_stable(
    not_intervening,
    "4.2.0",
    "4.1.0",
    [{"version": "4.0.0", "artifact_sha256": old_digest}],
)
try:
    resolve_verified_stable_baseline(not_intervening)
    raise AssertionError("non-intervening reconciliation must fail closed")
except StableBaselineResolutionError as exc:
    assert str(exc) == "stable_lineage_reconciled_candidate_not_intervening:4.2.0:4.1.0:4.0.0"

# Malformed reconciliation metadata is rejected before lineage is trusted.
malformed = Path(tempfile.mkdtemp())
write_stable(malformed, "5.0.0")
release = malformed / "releases/v5.1.0"
release.mkdir(parents=True)
artifact = release / "ZoeOS_v5.1.0_stable_step.json"
artifact.write_text(
    json.dumps({
        "schema": "zoeos.stable-step.v1",
        "version": "5.1.0",
        "stable_lineage_predecessor": "5.0.0",
        "stable_lineage_reconciled_candidates": {"version": "5.0.5"},
    }) + "\n",
    encoding="utf-8",
)
digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
(release / "SHA256SUMS.txt").write_text(f"{digest}  {artifact.name}\n", encoding="utf-8")
try:
    resolve_verified_stable_baseline(malformed)
    raise AssertionError("malformed reconciliation metadata must fail closed")
except StableBaselineResolutionError as exc:
    assert str(exc) == (
        "newer_stable_candidate_invalid:5.1.0:"
        "stable_lineage_reconciled_candidates_must_be_array"
    )

assert resolved_a["authority"]["mode"] == "advisory_inspection_only"
assert resolved_a["authority"]["may_execute_commands"] is False
assert resolved_a["authority"]["may_edit_files"] is False
assert resolved_a["authority"]["may_stage_or_push"] is False
assert resolved_a["authority"]["may_merge"] is False
assert resolved_a["authority"]["may_promote"] is False

print(json.dumps({
    "v0940_exact_parallel_candidate_reconciliation": "pass",
    "v0940_default_no_skip_rule_preserved": "pass",
    "v0940_reconciliation_digest_mismatch_rejected": "pass",
    "v0940_non_intervening_reconciliation_rejected": "pass",
    "v0940_malformed_reconciliation_metadata_rejected": "pass",
    "v0940_reconciliation_is_deterministic": "pass",
    "v0940_reconciliation_has_no_execution_authority": "pass",
}, indent=2))
