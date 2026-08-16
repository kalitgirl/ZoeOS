from __future__ import annotations

from dataclasses import dataclass,asdict
import hashlib,json

from .staging_request import TrustedStagingRequest

class LearnedTrustedStagingRequestError(ValueError):
    pass

@dataclass(frozen=True)
class LearnedTrustedStagingRequestVerification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self):
        return asdict(self)

def _canonical(value):
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",",":"),
        ensure_ascii=False,
    ).encode("utf-8")

def _sha256(value):
    return hashlib.sha256(value).hexdigest()

class LearnedTrustedStagingRequest:
    """
    Adapt a passing v0.59 learned-evidence readiness decision to the existing
    trusted-staging request contract without inventing missing state.

    Snapshot identity comes only from the sealed evidence. The v0.59 decision
    must match that evidence on fingerprint, provenance, baseline, files, tests,
    and readiness before delegation.
    """

    def __init__(self,*,trusted_test_ids=()):
        self.base=TrustedStagingRequest(trusted_test_ids=trusted_test_ids)

    def build(
        self,
        readiness_decision,
        evidence,
        *,
        target_branch,
        component_version,
    ):
        decision=dict(
            readiness_decision.to_dict()
            if hasattr(readiness_decision,"to_dict")
            else readiness_decision or {}
        )
        evidence=dict(evidence or {})
        reasons=[]

        if decision.get("ready_for_trusted_staging") is not True:
            reasons.append("learned_stage_readiness_not_passed")
        if decision.get("execution_authority") is not False:
            reasons.append("learned_stage_execution_authority_forbidden")

        evidence_fp=str(evidence.get("evidence_fingerprint") or "")
        if decision.get("evidence_fingerprint")!=evidence_fp:
            reasons.append("learned_evidence_fingerprint_mismatch")

        provenance_fp=str(
            evidence.get("learned_preflight_provenance_fingerprint") or ""
        )
        if len(provenance_fp)!=64:
            reasons.append("learned_preflight_provenance_fingerprint_required")
        if decision.get("learned_preflight_provenance_fingerprint")!=provenance_fp:
            reasons.append("learned_preflight_provenance_fingerprint_mismatch")

        baseline=str(evidence.get("baseline_commit") or "")
        if decision.get("baseline_commit")!=baseline:
            reasons.append("learned_baseline_commit_mismatch")

        decision_files=tuple(sorted(str(x) for x in (decision.get("touched_files") or [])))
        evidence_files=tuple(sorted(str(x) for x in (evidence.get("touched_files") or [])))
        if decision_files!=evidence_files:
            reasons.append("learned_touched_files_mismatch")

        decision_tests=tuple(sorted(str(x) for x in (decision.get("required_tests") or [])))
        evidence_tests=tuple(sorted(str(x) for x in (evidence.get("required_tests") or [])))
        if decision_tests!=evidence_tests:
            reasons.append("learned_required_tests_mismatch")

        if evidence.get("learned_preflight_provenance_bound") is not True:
            reasons.append("learned_preflight_provenance_bound_required")

        snapshot_fp=str(evidence.get("snapshot_fingerprint") or "")
        if len(snapshot_fp)!=64:
            reasons.append("snapshot_fingerprint_required")

        reasons=tuple(dict.fromkeys(reasons))
        if reasons:
            raise LearnedTrustedStagingRequestError("|".join(reasons))

        adapted_decision={
            "ready_for_trusted_staging":True,
            "reasons":[],
            "evidence_fingerprint":evidence_fp,
            "baseline_commit":baseline,
            "snapshot_fingerprint":snapshot_fp,
            "touched_files":decision_files,
            "required_tests":decision_tests,
            "execution_authority":False,
        }

        request=self.base.build(
            adapted_decision,
            evidence,
            target_branch=target_branch,
            component_version=component_version,
        )

        request.pop("request_fingerprint",None)
        request.update({
            "learned_preflight_provenance_bound":True,
            "learned_preflight_provenance_fingerprint":provenance_fp,
            "original_learned_proposal_id":
                str(evidence.get("original_learned_proposal_id") or ""),
            "learned_recipe_fingerprint":
                str(evidence.get("learned_recipe_fingerprint") or ""),
            "learned_failure_key":
                str(evidence.get("learned_failure_key") or ""),
            "catalog_fingerprint":
                str(evidence.get("catalog_fingerprint") or ""),
            "sealed_recipe_fingerprint":
                str(evidence.get("sealed_recipe_fingerprint") or ""),
            "learned_stage_readiness_checked":True,
        })
        request["request_fingerprint"]=_sha256(_canonical(request))
        return request

    @staticmethod
    def verify(request):
        request=dict(request or {})
        base=TrustedStagingRequest.verify(request)
        reasons=list(base.reasons)

        if request.get("learned_preflight_provenance_bound") is not True:
            reasons.append("learned_preflight_provenance_bound_required")
        if request.get("learned_stage_readiness_checked") is not True:
            reasons.append("learned_stage_readiness_checked_required")

        for key in (
            "learned_preflight_provenance_fingerprint",
            "learned_recipe_fingerprint",
            "catalog_fingerprint",
            "sealed_recipe_fingerprint",
        ):
            if len(str(request.get(key) or ""))!=64:
                reasons.append(key+"_required")

        if not str(request.get("original_learned_proposal_id") or ""):
            reasons.append("original_learned_proposal_id_required")
        if not str(request.get("learned_failure_key") or ""):
            reasons.append("learned_failure_key_required")

        reasons=tuple(dict.fromkeys(reasons))
        return LearnedTrustedStagingRequestVerification(not reasons,reasons)
