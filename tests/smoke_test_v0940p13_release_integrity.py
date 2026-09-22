"""Verify Zoeevolution's package and preserved p12 predecessor in a clean shell."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from zoeos_integration.stable_baseline import resolve_verified_stable_baseline

RELEASE = ROOT / "releases/v0.94.0-p13"
NAME = "ZoeOS_v0.94.0-p13_stable_step.json"
raw = (RELEASE / NAME).read_bytes()
digest = hashlib.sha256(raw).hexdigest()
assert (RELEASE / "SHA256SUMS.txt").read_text() == f"{digest}  {NAME}\n"
artifact = json.loads(raw)
assert artifact["schema"] == "zoeos.stable-maintenance-step.v1"
assert artifact["version"] == "0.94.0-p13"
assert artifact["product"] == "Zoeevolution"
assert artifact["repository"] == "kalitgirl/ZoeOS"
assert artifact["authority_added"] is False
assert artifact["authority"] and all(value is False for value in artifact["authority"].values())
base = artifact["stable_base"]
assert base == {
    "version": "0.94.0-p12",
    "artifact": "releases/v0.94.0-p12/ZoeOS_v0.94.0-p12_stable_step.json",
    "artifact_sha256": "b60f996f17ec5cb3716bd803b6dbbc34e7af412f25c073319d32a3cddd8fcec6",
    "immutable": True,
}
assert hashlib.sha256((ROOT / base["artifact"]).read_bytes()).hexdigest() == base["artifact_sha256"]
for relative in artifact["implementation"]["files"]:
    path = ROOT / relative
    assert path.is_file() and not path.is_symlink(), relative
assert artifact["compatibility"]["new_http_or_chat_apply_route"] is False
assert artifact["compatibility"]["legacy_entry_rejects_preparations"] is True
resolution = resolve_verified_stable_baseline(ROOT)
assert resolution["latest_stable_version"] == "0.94.0"
assert resolution["stable_lineage"]["continuity_verified"] is True
print(json.dumps({"p13_package": "pass", "p12_preserved": "pass", "sha256": digest}, sort_keys=True))
