from __future__ import annotations

import hashlib
import json
from pathlib import Path

from zoeos_integration.stable_baseline import resolve_verified_stable_baseline
from skills.evolution.safe_evolution_proposal_engine import VERSION as EVOLUTION_VERSION
from skills.evolution.runner import COMPONENT_VERSION

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "releases" / "v0.94.0-p9"
NAME = "ZoeOS_v0.94.0-p9_stable_step.json"
P8 = ROOT / "releases" / "v0.94.0-p8" / "ZoeOS_v0.94.0-p8_stable_step.json"
P8_SHA = "d056e5bcda26877113ba597f5799b25af61a158554722f303ac93ee2e8e9510c"


def digest(path: Path) -> str:
    assert path.is_file() and not path.is_symlink(), str(path)
    return hashlib.sha256(path.read_bytes()).hexdigest()


artifact_path = RELEASE / NAME
artifact_sha = digest(artifact_path)
payload = json.loads(artifact_path.read_text(encoding="utf-8"))
assert (RELEASE / "SHA256SUMS.txt").read_text(encoding="utf-8") == f"{artifact_sha}  {NAME}\n"
assert payload["schema"] == "zoeos.stable-maintenance-step.v1"
assert payload["version"] == "0.94.0-p9"
assert payload["repository"] == "kalitgirl/ZoeOS"
assert payload["stable_base"] == {
    "version": "0.94.0-p8",
    "artifact": "releases/v0.94.0-p8/ZoeOS_v0.94.0-p8_stable_step.json",
    "artifact_sha256": P8_SHA,
    "immutable": True,
}
assert digest(P8) == P8_SHA
assert payload["authority_added"] is False
assert all(value is False for value in payload["authority"].values())
assert payload["implementation"]["component_version"] == "0.2.0"
assert payload["implementation"]["runtime_validation_run"] == 742
assert payload["implementation"]["source_snapshot_run"] == 87
assert payload["implementation"]["red_commit"] == "59a6bb84e6b7d081697f3af69c50ee8c8a1e8d6e"
assert payload["implementation"]["implementation_commit"] == "1a09640ac4cfa8bc7de286cc0b79f87abf937939"
assert payload["implementation"]["implementation_tree"] == "906f5490e1e5649e06f88574db3bf3c3924f60f7"
assert payload["packaging_learning"]["failed_runtime_run"] == 747
assert payload["packaging_learning"]["resolution"].startswith("Package this bounded Evolution Core improvement as v0.94.0-p9")

manifest = json.loads((ROOT / "skills/evolution/manifest.json").read_text(encoding="utf-8"))
assert manifest["metadata"]["component_version"] == EVOLUTION_VERSION
assert manifest["metadata"]["persistent_runtime_learning"] is True
assert manifest["metadata"]["repository_actions_allowed"] is False
assert manifest["metadata"]["self_modification_allowed"] is False
assert manifest["metadata"]["runtime_state_write_scope"] == ".zoeos_runtime/evolution/evolution-journal.json"
assert "tests/smoke_test_v0950_evolution_journal.py" in manifest["tests"]

policy = json.loads((ROOT / "skills/evolution/EVOLUTION_CORE_POLICY.json").read_text(encoding="utf-8"))
assert policy["component_version"] == EVOLUTION_VERSION
assert policy["journal"]["max_records"] == 256
assert policy["journal"]["verified_success_confidence_delta"] == 0.05
assert policy["journal"]["failure_confidence_delta"] == -0.1

source = (ROOT / "skills/evolution/evolution_journal.py").read_text(encoding="utf-8")
assert "MAX_RECORDS = 256" in source
assert "journal_integrity_failed" in source
assert "sensitive_evidence_key_rejected" in source
for forbidden in ("import subprocess", "import socket", "from urllib", "import requests"):
    assert forbidden not in source, forbidden

runner = (ROOT / "skills/evolution/runner.py").read_text(encoding="utf-8")
assert COMPONENT_VERSION == EVOLUTION_VERSION
assert tuple(map(int, EVOLUTION_VERSION.split("."))) >= (0, 2, 0)
assert 'action == "journal_status"' in runner
assert 'action == "journal_append"' in runner
assert '"repository_actions_allowed": False' in runner
assert '"source_modification_allowed": False' in runner

resolution = resolve_verified_stable_baseline(ROOT)
assert resolution["latest_stable_version"] == "0.94.0"
assert resolution["stable_lineage"]["continuity_verified"] is True
assert not (ROOT / "releases" / "v0.95.0").exists()

print(json.dumps({
    "v0940p9_artifact_checksum": "pass",
    "v0940p9_p8_maintenance_lineage": "pass",
    "v0940p9_numeric_stable_lineage_preserved": "pass",
    "v0940p9_implementation_validation_binding": "pass",
    "v0940p9_packaging_failure_learned": "pass",
    "v0940p9_evolution_manifest_policy_binding": "pass",
    "v0940p9_no_added_repository_authority": "pass"
}, sort_keys=True))
