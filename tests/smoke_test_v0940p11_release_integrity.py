from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from zoeos_integration.stable_baseline import resolve_verified_stable_baseline

RELEASE = ROOT / "releases" / "v0.94.0-p11"
NAME = "ZoeOS_v0.94.0-p11_stable_step.json"
P10 = ROOT / "releases" / "v0.94.0-p10" / "ZoeOS_v0.94.0-p10_stable_step.json"
P10_SHA = "4d994590e20d71a817524e6cb5d4db8327b29807e61aebe04f0d4c5a6cb4d307"


def digest(path: Path) -> str:
    assert path.is_file() and not path.is_symlink(), str(path)
    return hashlib.sha256(path.read_bytes()).hexdigest()


artifact_path = RELEASE / NAME
artifact_sha = digest(artifact_path)
print(f"V0940P11_ARTIFACT_SHA256={artifact_sha}")
payload = json.loads(artifact_path.read_text(encoding="utf-8"))
checksum = (RELEASE / "SHA256SUMS.txt").read_text(encoding="utf-8")
assert checksum == f"{artifact_sha}  {NAME}\n", (checksum, artifact_sha)
assert payload["schema"] == "zoeos.stable-maintenance-step.v1"
assert payload["version"] == "0.94.0-p11"
assert payload["repository"] == "kalitgirl/ZoeOS"
assert payload["stable_base"] == {
    "version": "0.94.0-p10",
    "artifact": "releases/v0.94.0-p10/ZoeOS_v0.94.0-p10_stable_step.json",
    "artifact_sha256": P10_SHA,
    "immutable": True,
}
assert digest(P10) == P10_SHA
assert payload["authority_added"] is False
assert all(value is False for value in payload["authority"].values())
assert payload["implementation"]["component_version"] == "0.1.0"
assert payload["implementation"]["red_commit"] == "2f8d1c67a0e21fcca4039c2638d163d800e45590"
assert payload["implementation"]["implementation_commit"] == "28467eeb354a3e565524edd9c6b2514b04e42f02"
assert payload["implementation"]["implementation_runtime_validation"] == {
    "run_number": 776,
    "status": "success",
}
assert payload["validation"]["tdd_red"] == "observed_on_test_only_commit"
assert payload["validation"]["packaged_head_remote_ci"] == "required_before_merge"

for relative in payload["implementation"]["files"]:
    path = ROOT / relative
    assert path.is_file() and not path.is_symlink(), relative

manifest = json.loads((ROOT / "skills/evolution/snapshot_bound_proposal_manifest.json").read_text(encoding="utf-8"))
assert manifest["component_id"] == "evolution_snapshot_bound_proposal_preparer"
assert manifest["component_version"] == "0.1.0"
assert manifest["writes_state"] is False
assert manifest["advisory_only"] is True
assert manifest["repository_actions_allowed"] is False
assert manifest["source_modification_allowed"] is False
assert manifest["execution_authority_granted"] is False
assert manifest["memory_persistence_allowed"] is False
assert "verify_current" in manifest["freshness_requirement"]
assert "tests/smoke_test_v0940p11_snapshot_bound_proposal.py" in manifest["tests"]

source = (ROOT / "skills/evolution/snapshot_bound_proposal.py").read_text(encoding="utf-8")
assert "class SnapshotBoundProposalPreparer" in source
assert "learning_snapshot_not_current" in source
assert "verified_learning_snapshot_fingerprint" in source
assert "raw_learned_outcomes_forbidden" in source
for forbidden in (
    "import subprocess",
    "import socket",
    "from urllib",
    "import requests",
    "import httpx",
):
    assert forbidden not in source, forbidden

docs = (ROOT / "skills/evolution/SNAPSHOT_BOUND_PROPOSAL.md").read_text(encoding="utf-8")
assert "verify_current" in docs
assert "advisory evidence only" in docs
assert "raw mutable development outcomes are not re-trusted" in docs

resolution = resolve_verified_stable_baseline(ROOT)
assert resolution["latest_stable_version"] == "0.94.0"
assert resolution["stable_lineage"]["continuity_verified"] is True
assert not (ROOT / "releases" / "v0.95.0").exists()

print(json.dumps({
    "v0940p11_artifact_checksum": "pass",
    "v0940p11_p10_maintenance_lineage": "pass",
    "v0940p11_snapshot_bound_manifest": "pass",
    "v0940p11_no_added_edit_git_execution_memory_authority": "pass",
    "v0940p11_tdd_red_and_implementation_ci_recorded": "pass",
}, sort_keys=True))
