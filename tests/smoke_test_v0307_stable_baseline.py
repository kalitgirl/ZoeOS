import hashlib
import json
import tempfile
from pathlib import Path

from zoeos_integration.stable_baseline import (
    StableBaselineResolutionError,
    resolve_verified_stable_baseline,
)

ROOT = Path(__file__).resolve().parents[1]
CURRENT_VERIFIED_HEAD = "edc7e03c68fbb828ae50d9a7db6213ecd923ef45"


def version_tuple(value: str) -> tuple[int, int, int]:
    return tuple(int(part) for part in value.split("."))


def write_stable(root: Path, version: str, *, artifact_version: str | None = None) -> tuple[Path, Path]:
    release = root / "releases" / f"v{version}"
    release.mkdir(parents=True, exist_ok=True)
    artifact = release / f"ZoeOS_v{version}_stable_step.json"
    payload = {
        "schema": "zoeos.stable-step.v1",
        "version": artifact_version or version,
        "name": "fixture",
    }
    artifact.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
    checksum = release / "SHA256SUMS.txt"
    checksum.write_text(f"{digest}  {artifact.name}\n", encoding="utf-8")
    return artifact, checksum


actual_a = resolve_verified_stable_baseline(ROOT, current_repository_commit_sha=CURRENT_VERIFIED_HEAD)
actual_b = resolve_verified_stable_baseline(ROOT, current_repository_commit_sha=CURRENT_VERIFIED_HEAD)
assert actual_a == actual_b
assert version_tuple(actual_a["latest_stable_version"]) >= (0, 30, 5)
actual_artifact = ROOT / actual_a["latest_stable_artifact"]
assert actual_artifact.is_file()
assert hashlib.sha256(actual_artifact.read_bytes()).hexdigest() == actual_a["artifact_sha256"]
assert actual_a["current_repository_commit_sha"] == CURRENT_VERIFIED_HEAD
assert actual_a["repository_head_is_separate_from_stable_release_identity"] is True

fixture = Path(tempfile.mkdtemp())
write_stable(fixture, "1.0.0")
write_stable(fixture, "1.1.0")
selected = resolve_verified_stable_baseline(fixture)
assert selected["latest_stable_version"] == "1.1.0"

checksum_tamper = Path(tempfile.mkdtemp())
write_stable(checksum_tamper, "1.0.0")
_, latest_checksum = write_stable(checksum_tamper, "1.1.0")
latest_checksum.write_text(f"{'0' * 64}  ZoeOS_v1.1.0_stable_step.json\n", encoding="utf-8")
try:
    resolve_verified_stable_baseline(checksum_tamper)
    raise AssertionError("tampered newest stable checksum must fail closed")
except StableBaselineResolutionError as exc:
    assert str(exc) == "newer_stable_candidate_invalid:1.1.0:stable_artifact_checksum_mismatch"

incomplete = Path(tempfile.mkdtemp())
write_stable(incomplete, "1.0.0")
newer_release = incomplete / "releases/v1.1.0"
newer_release.mkdir(parents=True)
(newer_release / "ZoeOS_v1.1.0_stable_step.json").write_text(
    json.dumps({"schema": "zoeos.stable-step.v1", "version": "1.1.0"}),
    encoding="utf-8",
)
try:
    resolve_verified_stable_baseline(incomplete)
    raise AssertionError("newer incomplete stable candidate must block fallback")
except StableBaselineResolutionError as exc:
    assert str(exc) == "newer_stable_candidate_invalid:1.1.0:stable_artifact_checksum_pair_incomplete"

version_mismatch = Path(tempfile.mkdtemp())
write_stable(version_mismatch, "1.0.0")
write_stable(version_mismatch, "1.1.0", artifact_version="9.9.9")
try:
    resolve_verified_stable_baseline(version_mismatch)
    raise AssertionError("newer artifact version mismatch must block fallback")
except StableBaselineResolutionError as exc:
    assert str(exc) == "newer_stable_candidate_invalid:1.1.0:stable_artifact_version_mismatch"

head_fixture = Path(tempfile.mkdtemp())
write_stable(head_fixture, "2.0.0")
head_evidence = resolve_verified_stable_baseline(
    head_fixture,
    current_repository_commit_sha="a" * 40,
)
assert head_evidence["latest_stable_version"] == "2.0.0"
assert head_evidence["current_repository_commit_sha"] == "a" * 40
assert head_evidence["repository_head_is_separate_from_stable_release_identity"] is True
assert resolve_verified_stable_baseline(
    head_fixture,
    current_repository_commit_sha="b" * 64,
)["current_repository_commit_sha"] == "b" * 64
try:
    resolve_verified_stable_baseline(head_fixture, current_repository_commit_sha="c" * 41)
    raise AssertionError("intermediate-length object identity must be rejected")
except StableBaselineResolutionError as exc:
    assert str(exc) == "current_repository_commit_sha_invalid"

dangling = Path(tempfile.mkdtemp())
write_stable(dangling, "1.0.0")
dangling_release = dangling / "releases/v1.1.0"
dangling_release.mkdir(parents=True)
(dangling_release / "ZoeOS_v1.1.0_stable_step.json").symlink_to("missing-stable-artifact.json")
try:
    resolve_verified_stable_baseline(dangling)
    raise AssertionError("dangling newer stable artifact path must block fallback")
except StableBaselineResolutionError as exc:
    assert str(exc) == "newer_stable_candidate_invalid:1.1.0:stable_artifact_checksum_pair_not_regular_files"

assert actual_a["authority"]["mode"] == "advisory_inspection_only"
assert actual_a["authority"]["may_execute_commands"] is False
assert actual_a["authority"]["may_edit_files"] is False
assert actual_a["authority"]["may_stage_or_push"] is False
assert actual_a["authority"]["may_merge"] is False
assert actual_a["authority"]["may_promote"] is False

print(json.dumps({
    "v0307_existing_verified_stable_resolves": "pass",
    "v0307_newest_verified_candidate_selected": "pass",
    "v0307_tampered_checksum_rejected": "pass",
    "v0307_newer_malformed_candidate_blocks_fallback": "pass",
    "v0307_artifact_version_mismatch_rejected": "pass",
    "v0307_head_evidence_kept_separate": "pass",
    "v0307_intermediate_commit_hash_rejected": "pass",
    "v0307_dangling_stable_symlink_rejected": "pass",
    "v0307_resolver_deterministic": "pass",
    "v0307_resolver_has_no_execution_authority": "pass"
}, indent=2))
