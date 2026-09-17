from __future__ import annotations

import hashlib
import json
from pathlib import Path
from release_baseline import historical_digest

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "releases" / "v0.94.0-p8"
NAME = "ZoeOS_v0.94.0-p8_stable_step.json"
P7 = ROOT / "releases" / "v0.94.0-p7" / "ZoeOS_v0.94.0-p7_stable_step.json"
P7_SHA = "5470229ea743355adbd46150ab3ac9c4e59cd161cf133e6b5d70a96cc7e2a48a"


def digest(path: Path) -> str:
    assert path.is_file() and not path.is_symlink(), str(path)
    return hashlib.sha256(path.read_bytes()).hexdigest()


artifact_path = RELEASE / NAME
payload = json.loads(artifact_path.read_text(encoding="utf-8"))
assert payload["schema"] == "zoeos.stable-maintenance-step.v1"
assert payload["version"] == "0.94.0-p8"
assert payload["repository"] == "kalitgirl/ZoeOS"
assert payload["stable_base"] == {
    "version": "0.94.0-p7",
    "artifact": "releases/v0.94.0-p7/ZoeOS_v0.94.0-p7_stable_step.json",
    "artifact_sha256": P7_SHA,
    "immutable": True,
    "verified_repository_commit": "179dbbde5e4e4d4e658fa353b278459ed862d212",
}
assert digest(P7) == P7_SHA
assert (RELEASE / "SHA256SUMS.txt").read_text(encoding="utf-8") == f"{digest(artifact_path)}  {NAME}\n"
for relative, expected in payload["implementation_files_sha256"].items():
    rel = Path(relative)
    assert not rel.is_absolute() and ".." not in rel.parts
    assert historical_digest(ROOT, 'v0.94.0-p8', relative) == expected, relative
assert payload["authority_added"] is False
assert payload["validation"]["remote_ci"] == "required_on_exact_packaged_candidate_before_promotion"
manifest = json.loads((ROOT / "zoeos_integration/PROJECT_STATE_ANCHOR_MANIFEST.json").read_text(encoding="utf-8"))
assert manifest["stable_base"]["sha256"] == P7_SHA
policy = json.loads((ROOT / "zoeos_integration/PROJECT_STATE_ANCHOR_POLICY.json").read_text(encoding="utf-8"))
assert policy["requirements"]["do_not_claim_commit_tree_equivalence"] is True
assert all(value is False for value in policy["authority"].values())
rules = json.loads((ROOT / "zoeos_integration/PROJECT_STATE_LEARNING_RULES_V0940P8.json").read_text(encoding="utf-8"))
assert len(rules["rules"]) >= 5 and rules["persistence_authority"] is False
source = (ROOT / "zoeos_integration/project_state_anchor.py").read_text(encoding="utf-8")
assert '"repository_commit_matches_tree_verified": False' in source
print(json.dumps({
    "v0940p8_artifact_checksum": "pass",
    "v0940p8_p7_lineage": "pass",
    "v0940p8_implementation_binding": "pass",
    "v0940p8_policy_manifest_learning_rules": "pass",
    "v0940p8_no_added_authority": "pass",
}, sort_keys=True))
