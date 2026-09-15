import hashlib
import json
from dataclasses import dataclass
from typing import Iterable, Mapping


class SelfBuildHandoffError(ValueError):
    pass


def _canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _sha256(value: object) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


@dataclass(frozen=True)
class HandoffVerification:
    ok: bool
    reasons: tuple[str, ...]


class SelfBuildHandoff:
    """Build and verify a deterministic, non-executable handoff for the next ZoeOS build loop."""

    REQUIRED_RESULT_KEYS = ("test_id", "status")
    ALLOWED_STATUSES = {"passed", "failed"}

    def build(
        self,
        *,
        base_version: str,
        proposed_version: str,
        base_commit: str,
        artifact_sha256: str,
        change_summary: str,
        touched_files: Iterable[str],
        test_results: Iterable[Mapping[str, str]],
        next_step: Mapping[str, object],
    ) -> dict:
        files = sorted(set(touched_files))
        tests = sorted((dict(x) for x in test_results), key=lambda x: x.get("test_id", ""))
        self._validate_inputs(base_version, proposed_version, base_commit, artifact_sha256, files, tests, next_step)
        passed = all(x["status"] == "passed" for x in tests)
        handoff = {
            "schema_version": 1,
            "component_version": proposed_version,
            "base_version": base_version,
            "base_commit": base_commit,
            "artifact_sha256": artifact_sha256,
            "change_summary": change_summary.strip(),
            "touched_files": files,
            "test_results": tests,
            "validation_status": "passed" if passed else "failed",
            "next_step": dict(next_step),
            "executable": False,
            "push_authority": False,
            "merge_authority": False,
            "promotion_authority": False,
            "claims_pushed": False,
            "claims_merged": False,
            "claims_promoted": False,
        }
        handoff["handoff_fingerprint"] = _sha256(handoff)
        return handoff

    def verify(self, handoff: Mapping[str, object]) -> HandoffVerification:
        reasons = []
        data = dict(handoff)
        fingerprint = data.pop("handoff_fingerprint", None)
        if not isinstance(fingerprint, str) or fingerprint != _sha256(data):
            reasons.append("handoff_fingerprint_mismatch")
        for key in ("executable", "push_authority", "merge_authority", "promotion_authority"):
            if data.get(key) is not False:
                reasons.append(f"{key}_must_be_false")
        for key in ("claims_pushed", "claims_merged", "claims_promoted"):
            if data.get(key) is not False:
                reasons.append(f"{key}_false_claim")
        tests = data.get("test_results")
        if not isinstance(tests, list) or not tests:
            reasons.append("test_results_required")
        else:
            expected = "passed" if all(x.get("status") == "passed" for x in tests if isinstance(x, dict)) else "failed"
            if data.get("validation_status") != expected:
                reasons.append("validation_status_mismatch")
        next_step = data.get("next_step")
        if not isinstance(next_step, dict) or next_step.get("executable") is not False:
            reasons.append("next_step_must_be_advisory")
        return HandoffVerification(not reasons, tuple(sorted(set(reasons))))

    def _validate_inputs(self, base_version, proposed_version, base_commit, artifact_sha256, files, tests, next_step):
        if not base_version or not proposed_version or base_version == proposed_version:
            raise SelfBuildHandoffError("distinct_versions_required")
        if len(base_commit) != 40 or any(c not in "0123456789abcdef" for c in base_commit.lower()):
            raise SelfBuildHandoffError("invalid_base_commit")
        if len(artifact_sha256) != 64 or any(c not in "0123456789abcdef" for c in artifact_sha256.lower()):
            raise SelfBuildHandoffError("invalid_artifact_sha256")
        if not files or any(p.startswith("/") or ".." in p.split("/") for p in files):
            raise SelfBuildHandoffError("unsafe_or_empty_touched_files")
        if not tests:
            raise SelfBuildHandoffError("test_results_required")
        seen = set()
        for result in tests:
            if any(k not in result for k in self.REQUIRED_RESULT_KEYS):
                raise SelfBuildHandoffError("malformed_test_result")
            if result["status"] not in self.ALLOWED_STATUSES:
                raise SelfBuildHandoffError("invalid_test_status")
            if result["test_id"] in seen:
                raise SelfBuildHandoffError("duplicate_test_id")
            seen.add(result["test_id"])
        if next_step.get("executable") is not False:
            raise SelfBuildHandoffError("next_step_must_be_advisory")
