from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

from zoeos_integration.project_state_anchor import snapshot_project_state
from zoeos_integration.safe_step_preparation import prepare_safe_step


def canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    release = root / "releases" / "v0.94.0-p8"
    release.mkdir(parents=True)
    artifact = release / "ZoeOS_v0.94.0-p8_stable_step.json"
    data = canonical({
        "schema": "zoeos.stable-maintenance-step.v1",
        "version": "0.94.0-p8",
        "repository": "kalitgirl/ZoeOS",
    }) + b"\n"
    artifact.write_bytes(data)
    checksum = release / "SHA256SUMS.txt"
    checksum.write_text(f"{hashlib.sha256(data).hexdigest()}  {artifact.name}\n", encoding="utf-8")
    tests = root / "tests"
    tests.mkdir()
    removed_test = tests / "test_old.py"
    removed_test.write_text("def test_old(): assert True\n", encoding="utf-8")

    before = snapshot_project_state(
        root,
        stable_artifact=artifact.relative_to(root).as_posix(),
        stable_checksum=checksum.relative_to(root).as_posix(),
        current_repository_commit_sha="a" * 40,
        max_files=100,
        max_total_bytes=1_000_000,
    )
    removed_test.unlink()
    after = snapshot_project_state(
        root,
        stable_artifact=artifact.relative_to(root).as_posix(),
        stable_checksum=checksum.relative_to(root).as_posix(),
        current_repository_commit_sha="b" * 40,
        max_files=100,
        max_total_bytes=1_000_000,
    )
    packet = prepare_safe_step(
        before,
        after,
        expected_previous_fingerprint=before["fingerprint_sha256"],
        expected_current_fingerprint=after["fingerprint_sha256"],
    )

    removed = "tests/test_old.py"
    assert removed in packet["delta"]["removed"]
    assert f"execute changed test with repository-declared runner: {removed}" not in packet["required_validation"]
    assert f"review removed test and confirm replacement or retained coverage: {removed}" in packet["required_validation"]

print(json.dumps({
    "v0940p9_removed_test_not_scheduled_for_execution": "pass",
    "v0940p9_removed_test_requires_coverage_review": "pass",
}, sort_keys=True))
