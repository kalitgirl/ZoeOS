from __future__ import annotations

from pathlib import Path
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "releases" / "v0.94.0-p1"
ARTIFACT = RELEASE / "ZoeOS_v0.94.0-p1_stable_step.json"
CHECKSUMS = RELEASE / "SHA256SUMS.txt"
HEX64 = re.compile(r"^[0-9a-f]{64}$")

payload = json.loads(ARTIFACT.read_text(encoding="utf-8"))
assert payload["schema"] == "zoeos.stable-maintenance-step.v1"
assert payload["version"] == "0.94.0-p1"
assert payload["stable_base"]["version"] == "0.94.0"
assert payload["stable_base"]["artifact_sha256"] == "32665bd5cdea9f4c7a696edb1fe343fb30f33d4083299320050be3528a8b1fe0"
assert payload["stable_base"]["immutable"] is True
assert payload["numeric_stable_resolver_identity_preserved"] is True

parts = CHECKSUMS.read_text(encoding="utf-8").strip().split()
assert len(parts) == 2
expected_digest, checksum_name = parts
assert HEX64.fullmatch(expected_digest)
assert checksum_name == ARTIFACT.name
assert hashlib.sha256(ARTIFACT.read_bytes()).hexdigest() == expected_digest

for relative_path, expected in sorted(payload["implementation_files_sha256"].items()):
    path = ROOT / relative_path
    assert path.is_file(), relative_path
    assert not path.is_symlink(), relative_path
    assert hashlib.sha256(path.read_bytes()).hexdigest() == expected, relative_path

authority = payload["authority"]
assert authority == {
    "may_edit_files": False,
    "may_execute_commands": False,
    "may_merge": False,
    "may_promote": False,
    "may_stage_or_push": False,
    "mode": "advisory_inspection_only",
}

print(json.dumps({
    "v0940p1_artifact_checksum": "pass",
    "v0940p1_implementation_hashes": "pass",
    "v0940p1_exact_stable_base_binding": "pass",
    "v0940p1_immutable_v0940_preserved": "pass",
    "v0940p1_no_execution_authority": "pass",
}, indent=2))
