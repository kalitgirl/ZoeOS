from __future__ import annotations
from dataclasses import dataclass, asdict
import hashlib, json
from .route_specific_handler_preparation import RouteSpecificHandlerPreparation

@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()
    def to_dict(self): return asdict(self)

def _c(v): return json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()

class RouteSpecificValidationHandlers:
    """Validation-only handlers. They emit sealed evidence and never mutate state."""

    def run(self, preparation, evidence, *, component_version):
        p = dict(preparation or {}); e = dict(evidence or {})
        reasons = list(RouteSpecificHandlerPreparation.verify(p).reasons)
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        if str(e.get("candidate_sha") or "") != str(p.get("candidate_sha") or ""):
            reasons.append("candidate_sha_mismatch")
        if str(e.get("candidate_branch") or "") != str(p.get("candidate_branch") or ""):
            reasons.append("candidate_branch_mismatch")

        handler = p.get("handler_kind")
        checks = {}
        if handler == "stable_lineage_admission_precheck":
            checks = {
                "candidate_sha_matches_work_item": e.get("candidate_sha") == p.get("candidate_sha"),
                "parent_sha_is_verified_stable": e.get("verified_parent_sha") == p.get("verified_parent_sha"),
                "validation_status_completed": e.get("validation_status") == "completed",
                "validation_conclusion_success": e.get("validation_conclusion") == "success",
                "admission_record_fingerprint_required": len(str(e.get("admission_record_fingerprint") or "")) == 64,
            }
        elif handler == "failed_candidate_quarantine_precheck":
            checks = {
                "candidate_sha_matches_work_item": e.get("candidate_sha") == p.get("candidate_sha"),
                "parent_sha_is_verified_stable": e.get("verified_parent_sha") == p.get("verified_parent_sha"),
                "validation_status_completed": e.get("validation_status") == "completed",
                "validation_conclusion_non_success": bool(e.get("validation_conclusion")) and e.get("validation_conclusion") != "success",
                "failed_step_present": bool(str(e.get("failed_step") or "").strip()),
                "quarantine_record_fingerprint_required": len(str(e.get("quarantine_record_fingerprint") or "")) == 64,
            }
        elif handler == "candidate_validation_recheck_preparation":
            status = str(e.get("validation_status") or "")
            conclusion = str(e.get("validation_conclusion") or "")
            checks = {
                "candidate_sha_matches_work_item": e.get("candidate_sha") == p.get("candidate_sha"),
                "candidate_branch_matches_work_item": e.get("candidate_branch") == p.get("candidate_branch"),
                "exact_commit_validation_must_be_refetched": e.get("exact_commit_refetched") is True,
                "no_stability_assumption_before_success": not (status != "completed" and bool(e.get("claims_verified_stable"))),
            }
            if status not in {"missing", "queued", "in_progress", "completed"}: reasons.append("invalid_recheck_status")
            if status != "completed" and conclusion: reasons.append("incomplete_recheck_must_not_have_conclusion")
        else:
            reasons.append("unsupported_handler_kind")

        if any(x not in checks for x in p.get("required_checks") or []):
            reasons.append("handler_required_check_contract_mismatch")
        passed = not reasons and all(checks.values())
        failed_checks = sorted(k for k, v in checks.items() if not v)
        identity = {
            "handler_preparation_fingerprint": p.get("handler_preparation_fingerprint"),
            "candidate_sha": p.get("candidate_sha"),
            "handler_kind": handler,
            "check_results": checks,
        }
        result = {
            "schema_version": 1,
            "component_version": str(component_version),
            "source": "route_specific_handler_preparation",
            "handler_preparation_fingerprint": p.get("handler_preparation_fingerprint"),
            "candidate_sha": p.get("candidate_sha"),
            "candidate_branch": p.get("candidate_branch"),
            "verified_parent_sha": p.get("verified_parent_sha"),
            "handler_kind": handler,
            "check_results": checks,
            "validation_passed": passed,
            "failed_checks": failed_checks,
            "validation_reasons": list(dict.fromkeys(reasons)),
            "evidence_only": True,
            "mutation_performed": False,
            "repository_action_performed": False,
            "lineage_mutation_performed": False,
            "learning_mutation_performed": False,
            "commands": [],
            "write_actions": [],
            "dedupe_key": _h(_c(identity)),
            "execution_authority": False,
            "file_modification_authority": False,
            "branch_creation_authority": False,
            "staging_authority": False,
            "push_authority": False,
            "merge_authority": False,
            "promotion_authority": False,
        }
        result["handler_validation_fingerprint"] = _h(_c(result))
        return result

    @staticmethod
    def verify(result):
        r = dict(result or {}); reasons = []
        fp = str(r.get("handler_validation_fingerprint") or "")
        m = dict(r); m.pop("handler_validation_fingerprint", None)
        if r.get("schema_version") != 1: reasons.append("schema_version")
        if len(fp) != 64: reasons.append("handler_validation_fingerprint_missing")
        elif _h(_c(m)) != fp: reasons.append("handler_validation_fingerprint_mismatch")
        if len(str(r.get("handler_preparation_fingerprint") or "")) != 64:
            reasons.append("handler_preparation_fingerprint_required")
        expected_pass = (not list(r.get("validation_reasons") or [])) and all((r.get("check_results") or {}).values())
        if r.get("validation_passed") is not expected_pass: reasons.append("validation_pass_false_claim")
        expected_failed = sorted(k for k, v in (r.get("check_results") or {}).items() if not v)
        if sorted(r.get("failed_checks") or []) != expected_failed: reasons.append("failed_checks_mismatch")
        if r.get("evidence_only") is not True: reasons.append("evidence_only_required")
        if list(r.get("commands") or []): reasons.append("commands_must_be_empty")
        if list(r.get("write_actions") or []): reasons.append("write_actions_must_be_empty")
        for k in (
            "mutation_performed", "repository_action_performed", "lineage_mutation_performed",
            "learning_mutation_performed", "execution_authority", "file_modification_authority",
            "branch_creation_authority", "staging_authority", "push_authority", "merge_authority",
            "promotion_authority",
        ):
            if r.get(k) is not False: reasons.append(k + "_must_be_false")
        return Verification(not reasons, tuple(dict.fromkeys(reasons)))
