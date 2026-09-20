from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from zoeos_integration.stable_baseline import resolve_verified_stable_baseline

RELEASE = ROOT / "releases" / "v0.94.0-p10"
NAME = "ZoeOS_v0.94.0-p10_stable_step.json"
P9 = ROOT / "releases" / "v0.94.0-p9" / "ZoeOS_v0.94.0-p9_stable_step.json"
P9_SHA = "832cd9c2ab2377febc804444cadb95ab533715581cc048387c7686535d46e170"


def digest(path: Path) -> str:
    assert path.is_file() and not path.is_symlink(), str(path)
    return hashlib.sha256(path.read_bytes()).hexdigest()


artifact_path = RELEASE / NAME
artifact_sha = digest(artifact_path)
print(f"V0940P10_ARTIFACT_SHA256={artifact_sha}")
payload = json.loads(artifact_path.read_text(encoding="utf-8"))
checksum = (RELEASE / "SHA256SUMS.txt").read_text(encoding="utf-8")
assert checksum == f"{artifact_sha}  {NAME}\n", (checksum, artifact_sha)
assert payload["schema"] == "zoeos.stable-maintenance-step.v1"
assert payload["version"] == "0.94.0-p10"
assert payload["repository"] == "kalitgirl/ZoeOS"
assert payload["stable_base"] == {
    "version": "0.94.0-p9",
    "artifact": "releases/v0.94.0-p9/ZoeOS_v0.94.0-p9_stable_step.json",
    "artifact_sha256": P9_SHA,
    "immutable": True,
}
assert digest(P9) == P9_SHA
assert payload["authority_added"] is False
assert all(value is False for value in payload["authority"].values())
assert payload["implementation"]["component_version"] == "0.1.0"
assert payload["implementation"]["red_commit"] == "63929beb1ade3600b5693d64a201667915f1cbc7"
assert payload["implementation"]["implementation_commit"] == "ec3f05d84fa9a075b7d803c55561cfc17705529b"
assert payload["validation"]["tdd_red"] == "observed_on_test_only_commit"
assert payload["validation"]["packaged_head_remote_ci"] == "required_before_merge"

for relative in payload["implementation"]["files"]:
    path = ROOT / relative
    assert path.is_file() and not path.is_symlink(), relative

manifest = json.loads((ROOT / "skills/evolution/learning_snapshot_manifest.json").read_text(encoding="utf-8"))
assert manifest["component_id"] == "evolution_learning_snapshot"
assert manifest["component_version"] == "0.1.0"
assert manifest["writes_state"] is False
assert manifest["advisory_only"] is True
assert manifest["repository_actions_allowed"] is False
assert manifest["source_modification_allowed"] is False
assert manifest["execution_authority_granted"] is False
assert manifest["freshness_anchor"] == "journal_fingerprint"
assert "tests/smoke_test_v0940p10_evolution_learning_snapshot.py" in manifest["tests"]

source = (ROOT / "skills/evolution/learning_snapshot.py").read_text(encoding="utf-8")
assert "class EvolutionLearningSnapshot" in source
assert "journal_fingerprint_stale" in source
assert "snapshot_fingerprint_mismatch" in source
assert "journal_verification_failed" in source
for forbidden in (
    "import subprocess",
    "import socket",
    "from urllib",
    "import requests",
    "import httpx",
):
    assert forbidden not in source, forbidden

instructions = (ROOT / "skills/evolution/LEARNING_SNAPSHOT.md").read_text(encoding="utf-8")
assert "verify_current" in instructions
assert "advisory evidence only" in instructions
assert "no network requirement" in instructions

resolution = resolve_verified_stable_baseline(ROOT)
assert resolution["latest_stable_version"] == "0.94.0"
assert resolution["stable_lineage"]["continuity_verified"] is True
assert not (ROOT / "releases" / "v0.95.0").exists()

print(json.dumps({
    "v0940p10_artifact_checksum": "pass",
    "v0940p10_p9_maintenance_lineage": "pass",
    "v0940p10_numeric_stable_lineage_preserved": "pass",
    "v0940p10_learning_snapshot_manifest_bound": "pass",
    "v0940p10_no_added_repository_or_execution_authority": "pass",
    "v0940p10_red_evidence_recorded": "pass",
}, sort_keys=True))
