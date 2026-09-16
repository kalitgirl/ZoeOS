from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "releases" / "v0.94.0-p6"
ARTIFACT = RELEASE / "ZoeOS_v0.94.0-p6_stable_step.json"
CHECKSUM = RELEASE / "SHA256SUMS.txt"
P5_ARTIFACT = ROOT / "releases" / "v0.94.0-p5" / "ZoeOS_v0.94.0-p5_stable_step.json"
P5_EXPECTED = "778d329dfa8f772acecd67adb1e4717f24e6e06b7562f3004e4a92cc6cf3d690"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    artifact = json.loads(ARTIFACT.read_text(encoding="utf-8"))
    checksum_parts = CHECKSUM.read_text(encoding="utf-8").strip().split()
    assert checksum_parts == [digest(ARTIFACT), ARTIFACT.name]
    assert artifact["schema"] == "zoeos.stable-maintenance-step.v1"
    assert artifact["version"] == "0.94.0-p6"
    assert artifact["stable_base"] == {
        "version": "0.94.0-p5",
        "artifact": "releases/v0.94.0-p5/ZoeOS_v0.94.0-p5_stable_step.json",
        "artifact_sha256": P5_EXPECTED,
        "immutable": True,
    }
    assert digest(P5_ARTIFACT) == P5_EXPECTED

    for rel, expected in sorted(artifact["implementation_files_sha256"].items()):
        path = ROOT / rel
        assert path.is_file(), rel
        assert not path.is_symlink(), rel
        assert digest(path) == expected, rel

    authority = artifact["authority"]
    for key in (
        "may_execute_commands",
        "may_edit_files",
        "may_persist_memory",
        "may_stage_or_push",
        "may_merge",
        "may_promote",
    ):
        assert authority[key] is False, key

    manifest = json.loads((ROOT / "zoeos_integration/PROJECT_STATE_ANCHOR_MANIFEST.json").read_text(encoding="utf-8"))
    assert manifest["stable_base"]["sha256"] == P5_EXPECTED
    policy = json.loads((ROOT / "zoeos_integration/PROJECT_STATE_ANCHOR_POLICY.json").read_text(encoding="utf-8"))
    assert policy["authority"]["may_promote"] is False
    rules = json.loads((ROOT / "zoeos_integration/PROJECT_STATE_LEARNING_RULES_V0940P6.json").read_text(encoding="utf-8"))
    assert len(rules["rules"]) >= 4
    assert rules["persistence_authority"] is False

    print(json.dumps({
        "v0940p6_artifact_checksum": "pass",
        "v0940p6_p5_lineage": "pass",
        "v0940p6_implementation_binding": "pass",
        "v0940p6_manifest_policy_learning_rules": "pass",
        "v0940p6_no_execution_or_persistence_authority": "pass",
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
