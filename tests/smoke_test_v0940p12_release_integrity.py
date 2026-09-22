"""Check the p12 package and preserved p11 publication in a clean shell."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from zoeos_integration.stable_baseline import resolve_verified_stable_baseline

RELEASE = ROOT / "releases/v0.94.0-p12"
NAME = "ZoeOS_v0.94.0-p12_stable_step.json"
raw = (RELEASE / NAME).read_bytes()
digest = hashlib.sha256(raw).hexdigest()
assert (RELEASE / "SHA256SUMS.txt").read_text() == f"{digest}  {NAME}\n"
artifact = json.loads(raw)
assert artifact["schema"] == "zoeos.stable-maintenance-step.v1"
assert artifact["version"] == "0.94.0-p12"
assert artifact["repository"] == "kalitgirl/ZoeOS"
assert artifact["authority_added"] is False
assert all(value is False for value in artifact["authority"].values())
base = artifact["stable_base"]
assert base == {
    "version": "0.94.0-p11",
    "artifact": "releases/v0.94.0-p11/ZoeOS_v0.94.0-p11_stable_step.json",
    "artifact_sha256": "946d2666b20c5ba315170a13501f6934beca8858e58643e685254c6298dbf827",
    "immutable": True,
}
assert hashlib.sha256((ROOT / base["artifact"]).read_bytes()).hexdigest() == base["artifact_sha256"]
assert artifact["compatibility"]["executor_source_kind"] == "host_verified_learning_snapshot"
assert artifact["compatibility"]["legacy_executor_accepts_preparation"] is False
for relative in artifact["implementation"]["files"]:
    assert (ROOT / relative).is_file(), relative
resolution = resolve_verified_stable_baseline(ROOT)
assert resolution["latest_stable_version"] == "0.94.0"
assert resolution["stable_lineage"]["continuity_verified"] is True
print(json.dumps({"p12_package": "pass", "p11_preserved": "pass", "sha256": digest}, sort_keys=True))
