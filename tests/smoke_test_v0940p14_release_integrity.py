"""Verify Zoeevolution p14 package, review contract and preserved p13 predecessor."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from zoeos_integration.evolution_review import SCHEMA
from zoeos_integration.stable_baseline import resolve_verified_stable_baseline

RELEASE = ROOT / "releases/v0.94.0-p14"
NAME = "ZoeOS_v0.94.0-p14_stable_step.json"
raw = (RELEASE / NAME).read_bytes()
digest = hashlib.sha256(raw).hexdigest()
print("p14_artifact_sha256=" + digest)
assert (RELEASE / "SHA256SUMS.txt").read_text() == f"{digest}  {NAME}\n"
artifact = json.loads(raw)
assert artifact["schema"] == "zoeos.stable-maintenance-step.v1"
assert artifact["version"] == "0.94.0-p14"
assert artifact["product"] == "Zoeevolution"
assert artifact["repository"] == "kalitgirl/ZoeOS"
assert artifact["authority_added"] is False
assert artifact["authority"] and all(value is False for value in artifact["authority"].values())
assert artifact["review_contract"]["packet_schema"] == SCHEMA
assert artifact["review_contract"]["stored_preview_digest_bound"] is True
assert artifact["review_contract"]["trusted_test_coverage_state"] == "declared_trusted_not_executed"
assert artifact["review_contract"]["owner_confirmation_requires_exact_review_fingerprint"] is True
assert artifact["review_contract"]["learning_write"] is False
base = artifact["stable_base"]
assert base == {
    "version": "0.94.0-p13",
    "artifact": "releases/v0.94.0-p13/ZoeOS_v0.94.0-p13_stable_step.json",
    "artifact_sha256": "80ca4bbb3a07bfe49a87d131d982cb759e3e4f3e57c073bdc1f674dd5cbaf0d0",
    "immutable": True,
}
assert hashlib.sha256((ROOT / base["artifact"]).read_bytes()).hexdigest() == base["artifact_sha256"]
for relative in artifact["implementation"]["files"]:
    path = ROOT / relative
    assert path.is_file() and not path.is_symlink(), relative
manifest = json.loads((ROOT / "zoeos_integration/evolution_owner_review_manifest.json").read_text())
assert manifest["component"] == "EvolutionOwnerReviewCoordinator"
assert manifest["component_version"] == "0.1.0"
assert all(value is False for value in manifest["authority"].values())
assert artifact["compatibility"]["new_http_or_chat_apply_route"] is False
assert artifact["compatibility"]["existing_zoecode_apply_path_unchanged"] is True
assert artifact["compatibility"]["versioned_zoecode_module_unchanged"] is True
resolution = resolve_verified_stable_baseline(ROOT)
assert resolution["latest_stable_version"] == "0.94.0"
assert resolution["stable_lineage"]["continuity_verified"] is True
print(json.dumps({"p14_package": "pass", "p13_preserved": "pass", "sha256": digest}, sort_keys=True))
