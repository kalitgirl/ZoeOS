import hashlib
import json
import tempfile
from pathlib import Path

from zoeos_integration.stable_baseline import (
    StableBaselineResolutionError,
    resolve_verified_stable_baseline,
)

ROOT = Path(__file__).resolve().parents[1]
CURRENT_HEAD = "cc6b999c03a1828a463dd19215b30d692f227538"


def write_stable(root: Path, version: str, predecessor: str | None = None) -> tuple[Path, Path]:
    release = root / "releases" / f"v{version}"
    release.mkdir(parents=True, exist_ok=True)
    artifact = release / f"ZoeOS_v{version}_stable_step.json"
    payload = {
        "schema": "zoeos.stable-step.v1",
        "version": version,
        "name": "fixture",
    }
    if predecessor is not None:
        payload["stable_lineage_predecessor"] = predecessor
    artifact.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
    checksum = release / "SHA256SUMS.txt"
    checksum.write_text(f"{digest}  {artifact.name}\n", encoding="utf-8")
    return artifact, checksum


actual_a = resolve_verified_stable_baseline(ROOT, current_repository_commit_sha=CURRENT_HEAD)
actual_b = resolve_verified_stable_baseline(ROOT, current_repository_commit_sha=CURRENT_HEAD)
assert actual_a == actual_b
lineage = actual_a["stable_lineage"]
assert lineage["continuity_verified"] is True
assert lineage["latest_version"] == actual_a["latest_stable_version"]
assert lineage["chain"][0]["version"] == actual_a["latest_stable_version"]
assert len(lineage["fingerprint_sha256"]) == 64

continuous = Path(tempfile.mkdtemp())
write_stable(continuous, "1.0.0")
write_stable(continuous, "1.1.0", "1.0.0")
write_stable(continuous, "1.2.0", "1.1.0")
resolved = resolve_verified_stable_baseline(continuous)
assert [item["version"] for item in resolved["stable_lineage"]["chain"]] == [
    "1.2.0", "1.1.0", "1.0.0"
]
assert resolved["stable_lineage"]["external_predecessor_anchor"] is None

external_anchor = Path(tempfile.mkdtemp())
write_stable(external_anchor, "2.0.0", "1.9.9")
anchored = resolve_verified_stable_baseline(external_anchor)
assert anchored["stable_lineage"]["external_predecessor_anchor"] == "1.9.9"
assert [item["version"] for item in anchored["stable_lineage"]["chain"]] == ["2.0.0"]

invalid_predecessor = Path(tempfile.mkdtemp())
_, predecessor_checksum = write_stable(invalid_predecessor, "3.0.0")
write_stable(invalid_predecessor, "3.1.0", "3.0.0")
predecessor_checksum.write_text(
    f"{'0' * 64}  ZoeOS_v3.0.0_stable_step.json\n",
    encoding="utf-8",
)
try:
    resolve_verified_stable_baseline(invalid_predecessor)
    raise AssertionError("referenced invalid predecessor must fail closed")
except StableBaselineResolutionError as exc:
    assert str(exc) == (
        "stable_lineage_referenced_invalid_predecessor:3.0.0:stable_artifact_checksum_mismatch"
    )

skipped = Path(tempfile.mkdtemp())
write_stable(skipped, "4.0.0")
write_stable(skipped, "4.1.0", "4.0.0")
write_stable(skipped, "4.2.0", "4.0.0")
try:
    resolve_verified_stable_baseline(skipped)
    raise AssertionError("latest stable may not skip an intervening verified stable candidate")
except StableBaselineResolutionError as exc:
    assert str(exc) == "stable_lineage_skips_verified_candidate:4.2.0:4.0.0:4.1.0"

forward = Path(tempfile.mkdtemp())
write_stable(forward, "5.0.0")
write_stable(forward, "5.1.0", "5.2.0")
try:
    resolve_verified_stable_baseline(forward)
    raise AssertionError("forward predecessor reference must be rejected")
except StableBaselineResolutionError as exc:
    assert str(exc) == (
        "newer_stable_candidate_invalid:5.1.0:stable_lineage_predecessor_must_be_older"
    )

legacy = Path(tempfile.mkdtemp())
write_stable(legacy, "6.0.0")
legacy_result = resolve_verified_stable_baseline(legacy)
assert legacy_result["stable_lineage"]["continuity_verified"] is True
assert legacy_result["stable_lineage"]["chain"][0]["stable_lineage_predecessor"] is None

assert actual_a["authority"]["mode"] == "advisory_inspection_only"
assert actual_a["authority"]["may_execute_commands"] is False
assert actual_a["authority"]["may_edit_files"] is False
assert actual_a["authority"]["may_stage_or_push"] is False
assert actual_a["authority"]["may_merge"] is False
assert actual_a["authority"]["may_promote"] is False

print(json.dumps({
    "v0308_current_stable_lineage_continuity_verified": "pass",
    "v0308_declared_predecessor_chain_verified": "pass",
    "v0308_external_predecessor_anchor_preserved": "pass",
    "v0308_referenced_invalid_predecessor_rejected": "pass",
    "v0308_skipped_verified_stable_rejected": "pass",
    "v0308_forward_predecessor_rejected": "pass",
    "v0308_legacy_root_without_lineage_preserved": "pass",
    "v0308_lineage_resolution_deterministic": "pass",
    "v0308_lineage_has_no_execution_authority": "pass"
}, indent=2))
