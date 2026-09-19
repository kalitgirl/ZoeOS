from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "releases" / "v0.94.0-p9"
NAME = "ZoeOS_v0.94.0-p9_stable_step.json"
P8 = ROOT / "releases" / "v0.94.0-p8" / "ZoeOS_v0.94.0-p8_stable_step.json"
P8_SHA = "d056e5bcda26877113ba597f5799b25af61a158554722f303ac93ee2e8e9510c"


def digest(path: Path) -> str:
    assert path.is_file() and not path.is_symlink(), str(path)
    return hashlib.sha256(path.read_bytes()).hexdigest()


artifact_path = RELEASE / NAME
payload = json.loads(artifact_path.read_text(encoding="utf-8"))
assert payload["schema"] == "zoeos.stable-maintenance-step.v1"
assert payload["version"] == "0.94.0-p9"
assert payload["repository"] == "kalitgirl/ZoeOS"
assert payload["stable_base"] == {
    "version": "0.94.0-p8",
    "artifact": "releases/v0.94.0-p8/ZoeOS_v0.94.0-p8_stable_step.json",
    "artifact_sha256": P8_SHA,
    "immutable": True,
    "verified_candidate_commit": "75344828314fcfafaa645a064910abbc3f4ad85c",
    "verified_merge_commit": "ae67a0f5b3874b3ad54ab90be3b074458e2373e7",
}
assert digest(P8) == P8_SHA
assert (RELEASE / "SHA256SUMS.txt").read_text(encoding="utf-8") == f"{digest(artifact_path)}  {NAME}\n"
for relative, expected in payload["implementation_files_sha256"].items():
    rel = Path(relative)
    assert not rel.is_absolute() and ".." not in rel.parts
    assert digest(ROOT / rel) == expected, relative
assert payload["authority_added"] is False
assert payload["validation"]["remote_ci"] == "required_on_exact_packaged_candidate_before_promotion"
manifest = json.loads((ROOT / "zoeos_integration/ANCHOR_BOUND_PLANNER_MANIFEST.json").read_text(encoding="utf-8"))
assert manifest["stable_base"]["sha256"] == P8_SHA
policy = json.loads((ROOT / "zoeos_integration/ANCHOR_BOUND_PLANNER_POLICY.json").read_text(encoding="utf-8"))
assert policy["requirements"]["require_unchanged_project_state_before_ready_handoff"] is True
assert policy["requirements"]["do_not_claim_commit_tree_equivalence"] is True
assert all(value is False for value in policy["authority"].values())
rules = json.loads((ROOT / "zoeos_integration/ANCHOR_BOUND_PLANNER_LEARNING_RULES_V0940P9.json").read_text(encoding="utf-8"))
assert len(rules["rules"]) >= 6 and rules["persistence_authority"] is False
source = (ROOT / "zoeos_integration/anchor_bound_planner.py").read_text(encoding="utf-8")
assert '"repository_commit_matches_tree_verified": False' in source
assert '"project_state_delta_requires_review"' in source
print(json.dumps({
    "v0940p9_artifact_checksum": "pass",
    "v0940p9_p8_lineage": "pass",
    "v0940p9_implementation_binding": "pass",
    "v0940p9_policy_manifest_learning_rules": "pass",
    "v0940p9_no_added_authority": "pass",
}, sort_keys=True))
