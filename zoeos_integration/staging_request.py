from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
import hashlib
import json
import re

SCHEMA_VERSION = 1

class StagingRequestError(ValueError):
    pass

@dataclass(frozen=True)
class StagingRequestVerification:
    ok: bool
    reasons: tuple[str, ...] = ()

    def to_dict(self):
        return asdict(self)

def _canonical(value):
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")

def _sha256(value):
    return hashlib.sha256(value).hexdigest()

class TrustedStagingRequest:
    """
    Create a deterministic, non-executable handoff record from a passing
    v0.31 StageReadinessDecision and its matching sealed change evidence.

    The request is data only. It cannot stage files, run tests, execute
    commands, push a branch, open a PR, merge, or promote a release.
    """

    def __init__(self, *, trusted_test_ids=()):
        self.trusted_test_ids = frozenset(str(x) for x in trusted_test_ids)

    @staticmethod
    def _safe_rel(value):
        path = Path(str(value))
        if path.is_absolute() or ".." in path.parts:
            raise StagingRequestError("staging_request_path_escape")
        return path.as_posix()

    @staticmethod
    def _branch_slug(value):
        slug = re.sub(r"[^a-z0-9._/-]+", "-", str(value).lower()).strip("-/")
        slug = re.sub(r"/+", "/", slug)
        if not slug or slug.startswith(".") or ".." in slug:
            raise StagingRequestError("invalid_target_branch")
        return slug[:120]

    def build(self, readiness_decision, evidence, *, target_branch, component_version):
        decision = dict(readiness_decision or {})
        evidence = dict(evidence or {})
        reasons = []

        if decision.get("ready_for_trusted_staging") is not True:
            reasons.append("stage_readiness_not_passed")
        if decision.get("execution_authority") is not False:
            reasons.append("stage_gate_execution_authority_forbidden")

        evidence_fp = str(evidence.get("evidence_fingerprint") or "")
        if not evidence_fp or decision.get("evidence_fingerprint") != evidence_fp:
            reasons.append("evidence_fingerprint_mismatch")

        baseline = str(evidence.get("baseline_commit") or "")
        if not baseline or decision.get("baseline_commit") != baseline:
            reasons.append("baseline_commit_mismatch")

        snapshot_fp = str(evidence.get("snapshot_fingerprint") or "")
        if not snapshot_fp or decision.get("snapshot_fingerprint") != snapshot_fp:
            reasons.append("snapshot_fingerprint_mismatch")

        decision_files = tuple(sorted(str(x) for x in (decision.get("touched_files") or [])))
        evidence_files = tuple(sorted(str(x) for x in (evidence.get("touched_files") or [])))
        if decision_files != evidence_files:
            reasons.append("touched_files_mismatch")

        touched_files = [self._safe_rel(rel) for rel in evidence_files]

        decision_tests = tuple(sorted(str(x) for x in (decision.get("required_tests") or [])))
        evidence_tests = tuple(sorted(str(x) for x in (evidence.get("required_tests") or [])))
        if decision_tests != evidence_tests:
            reasons.append("required_tests_mismatch")
        if not evidence_tests:
            reasons.append("required_tests_missing")

        if self.trusted_test_ids:
            for test_id in evidence_tests:
                if test_id not in self.trusted_test_ids:
                    reasons.append("untrusted_test_id:" + test_id)

        if evidence.get("execution_authority") is not False:
            reasons.append("evidence_execution_authority_forbidden")
        if evidence.get("claims_executed") is not False:
            reasons.append("executed_claim_forbidden")
        if evidence.get("claims_promoted") is not False:
            reasons.append("promoted_claim_forbidden")

        if not component_version:
            reasons.append("component_version_required")

        branch = self._branch_slug(target_branch)

        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise StagingRequestError("|".join(reasons))

        request = {
            "schema_version": SCHEMA_VERSION,
            "component_version": str(component_version),
            "baseline_commit": baseline,
            "target_branch": branch,
            "evidence_fingerprint": evidence_fp,
            "snapshot_fingerprint": snapshot_fp,
            "plan_fingerprint": str(evidence.get("plan_fingerprint") or ""),
            "proposal_id": str(evidence.get("proposal_id") or ""),
            "touched_files": sorted(dict.fromkeys(touched_files)),
            "required_test_ids": sorted(dict.fromkeys(evidence_tests)),
            "allowed_operations": [
                "verify_exact_baseline",
                "verify_exact_snapshot",
                "stage_declared_files_only",
                "run_registered_test_ids_only",
                "produce_validation_result",
            ],
            "forbidden_operations": [
                "execute_manifest_commands",
                "execute_shell_from_project_data",
                "stage_undeclared_files",
                "skip_declared_tests",
                "force_push",
                "merge_without_validation",
                "claim_success_before_tests_pass",
            ],
            "execution_authority": False,
            "push_authority": False,
            "merge_authority": False,
            "promotion_authority": False,
        }
        request["request_fingerprint"] = _sha256(_canonical(request))
        return request

    @staticmethod
    def verify(request):
        request = dict(request or {})
        reasons = []
        expected = request.get("request_fingerprint")
        material = dict(request)
        material.pop("request_fingerprint", None)

        if request.get("schema_version") != SCHEMA_VERSION:
            reasons.append("schema_version")
        if not isinstance(expected, str) or len(expected) != 64:
            reasons.append("request_fingerprint_missing")
        elif _sha256(_canonical(material)) != expected:
            reasons.append("request_fingerprint_mismatch")

        for key in (
            "execution_authority",
            "push_authority",
            "merge_authority",
            "promotion_authority",
        ):
            if request.get(key) is not False:
                reasons.append(key + "_must_be_false")

        required_forbidden = {
            "execute_manifest_commands",
            "execute_shell_from_project_data",
            "stage_undeclared_files",
            "skip_declared_tests",
            "force_push",
            "merge_without_validation",
            "claim_success_before_tests_pass",
        }
        if not required_forbidden.issubset(set(request.get("forbidden_operations") or [])):
            reasons.append("forbidden_operations_incomplete")

        return StagingRequestVerification(not reasons, tuple(reasons))

    @staticmethod
    def write(request, path):
        verification = TrustedStagingRequest.verify(request)
        if not verification.ok:
            raise StagingRequestError(
                "invalid_staging_request:" + ",".join(verification.reasons)
            )
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(path.suffix + ".tmp")
        temp.write_text(
            json.dumps(request, sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
        )
        temp.replace(path)
        return path
