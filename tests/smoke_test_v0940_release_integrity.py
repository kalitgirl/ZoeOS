import hashlib
import json
from pathlib import Path

from zoeos_integration.stable_baseline import resolve_verified_stable_baseline

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "releases/v0.94.0"
ARTIFACT = RELEASE / "ZoeOS_v0.94.0_stable_step.json"
CHECKSUM = RELEASE / "SHA256SUMS.txt"

payload = json.loads(ARTIFACT.read_text(encoding="utf-8"))
checksum_parts = CHECKSUM.read_text(encoding="utf-8").strip().split()
assert len(checksum_parts) == 2
expected_digest, checksum_name = checksum_parts
assert checksum_name == ARTIFACT.name
assert hashlib.sha256(ARTIFACT.read_bytes()).hexdigest() == expected_digest

assert payload["schema"] == "zoeos.stable-step.v1"
assert payload["version"] == "0.94.0"
assert payload["status"] in {"packaged_stable_step_candidate", "validated_stable_step"}
assert payload["stable_lineage_predecessor"] == "0.32.0"
assert payload["stable_lineage_reconciled_candidates"] == [
    {
        "version": "0.93.0",
        "artifact_sha256": "c72d343646eb66fe564c4811f248dccdcb1ec38f259ed7c946e14498a909f9f2",
    }
]

for relative, digest in payload["implementation_files_sha256"].items():
    path = ROOT / relative
    assert path.is_file(), relative
    assert hashlib.sha256(path.read_bytes()).hexdigest() == digest, relative

resolution_a = resolve_verified_stable_baseline(ROOT)
resolution_b = resolve_verified_stable_baseline(ROOT)
assert resolution_a == resolution_b
assert resolution_a["latest_stable_version"] == "0.94.0"
assert [entry["version"] for entry in resolution_a["stable_lineage"]["chain"][:3]] == [
    "0.94.0",
    "0.32.0",
    "0.31.1",
]
assert resolution_a["stable_lineage"]["reconciled_parallel_candidates"] == [
    {
        "reconciled_by": "0.94.0",
        "predecessor": "0.32.0",
        "version": "0.93.0",
        "artifact_sha256": "c72d343646eb66fe564c4811f248dccdcb1ec38f259ed7c946e14498a909f9f2",
    }
]
assert resolution_a["authority"]["may_execute_commands"] is False
assert resolution_a["authority"]["may_edit_files"] is False
assert resolution_a["authority"]["may_stage_or_push"] is False
assert resolution_a["authority"]["may_merge"] is False
assert resolution_a["authority"]["may_promote"] is False

print(json.dumps({
    "v0940_artifact_checksum_matches": "pass",
    "v0940_implementation_hashes_match": "pass",
    "v0940_current_repository_lineage_reconciles": "pass",
    "v0940_release_integrity_deterministic": "pass",
}, indent=2))
