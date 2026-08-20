from __future__ import annotations
from dataclasses import dataclass, asdict
import hashlib, json

class VerifiedCommitExecutionReadinessGateError(ValueError):
    pass

@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()
    def to_dict(self):
        return asdict(self)

def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

def _sha256(value):
    return hashlib.sha256(value).hexdigest()

class VerifiedCommitExecutionReadinessGate:
    """
    Bind a fingerprint-valid commit-preparation authorization to concrete passing
    evidence for every required test before local commit execution may proceed.

    This gate is deliberately non-executing:
    - no project command;
    - no Git mutation;
    - no commit;
    - no push;
    - no merge, release, or promotion.
    """

    @staticmethod
    def _verify_commit_authorization(auth):
        a=dict(auth or {})
        reasons=[]
        fp=str(a.get("commit_preparation_fingerprint") or "")
        material=dict(a)
        material.pop("commit_preparation_fingerprint",None)
        if a.get("schema_version")!=1:
            reasons.append("authorization_schema_version")
        if len(fp)!=64:
            reasons.append("commit_preparation_fingerprint_missing")
        elif _sha256(_canonical(material))!=fp:
            reasons.append("commit_preparation_fingerprint_mismatch")

        required=[str(x).strip() for x in (a.get("required_tests") or []) if str(x).strip()]
        if not required:
            reasons.append("required_tests_missing")
        if len(required)!=len(set(required)):
            reasons.append("duplicate_required_tests")
        if not str(a.get("rollback_plan") or "").strip():
            reasons.append("rollback_plan_missing")
        if a.get("commit_scope")!="local_only":
            reasons.append("commit_scope_must_be_local_only")

        for key in (
            "staged_path_set_reverified",
            "staged_blob_hashes_reverified",
            "unstaged_tracked_tree_clean_verified",
            "no_unexpected_untracked_files_verified",
            "local_commit_authorized_next",
            "authorization_only",
        ):
            if a.get(key) is not True:
                reasons.append(key+"_required")

        for key in (
            "network_action_performed",
            "repository_action_performed",
            "project_command_executed",
            "commit_created",
            "push_performed",
        ):
            if a.get(key) is not False:
                reasons.append(key+"_must_be_false")

        return tuple(dict.fromkeys(reasons))

    def verify(self, commit_authorization, test_evidence, *, component_version):
        a=dict(commit_authorization or {})
        evidence=[dict(x or {}) for x in (test_evidence or [])]
        reasons=list(self._verify_commit_authorization(a))

        if not str(component_version or "").strip():
            reasons.append("component_version_required")

        required=[str(x).strip() for x in (a.get("required_tests") or []) if str(x).strip()]
        by_name={}
        for row in evidence:
            name=str(row.get("test_name") or "").strip()
            if not name:
                reasons.append("test_name_required")
                continue
            if name in by_name:
                reasons.append("duplicate_test_evidence")
                continue
            by_name[name]=row

        if set(by_name)!=set(required):
            reasons.append("test_evidence_set_mismatch")

        normalized=[]
        for name in sorted(required):
            row=by_name.get(name,{})
            if row.get("status")!="completed":
                reasons.append("test_not_completed")
            if row.get("conclusion")!="success":
                reasons.append("test_not_successful")

            evidence_hash=str(row.get("evidence_sha256") or "")
            if len(evidence_hash)!=64:
                reasons.append("evidence_sha256_required")
            else:
                try:
                    int(evidence_hash,16)
                except ValueError:
                    reasons.append("evidence_sha256_must_be_hex")

            normalized.append({
                "test_name":name,
                "status":"completed",
                "conclusion":"success",
                "evidence_sha256":evidence_hash,
                "evidence_label":str(row.get("evidence_label") or "").strip(),
            })

        reasons=tuple(dict.fromkeys(reasons))
        if reasons:
            raise VerifiedCommitExecutionReadinessGateError("|".join(reasons))

        decision={
            "schema_version":1,
            "component_version":str(component_version),
            "record_kind":"zoeos_verified_commit_execution_readiness",
            "source_commit_preparation_fingerprint":a["commit_preparation_fingerprint"],
            "candidate_id":str(a["candidate_id"]),
            "exact_staged_file_count":int(a["exact_staged_file_count"]),
            "exact_staged_paths":list(a["exact_staged_paths"]),
            "exact_staged_hashes":dict(a["exact_staged_hashes"]),
            "verified_test_count":len(normalized),
            "verified_test_evidence":normalized,
            "required_test_set_exact":True,
            "all_required_tests_completed":True,
            "all_required_tests_successful":True,
            "all_test_evidence_hashes_valid":True,
            "rollback_plan":str(a["rollback_plan"]),
            "commit_scope":"local_only",
            "local_commit_execution_permitted_next":True,
            "readiness_only":True,
            "network_action_performed":False,
            "repository_action_performed":False,
            "project_command_executed":False,
            "code_modified":False,
            "commit_created":False,
            "push_performed":False,
            "merge_performed":False,
            "promotion_performed":False,
        }
        decision["commit_execution_readiness_fingerprint"]=_sha256(_canonical(decision))
        return decision

    @staticmethod
    def verify_decision(decision):
        d=dict(decision or {})
        reasons=[]
        fp=str(d.get("commit_execution_readiness_fingerprint") or "")
        material=dict(d)
        material.pop("commit_execution_readiness_fingerprint",None)
        if d.get("schema_version")!=1:
            reasons.append("schema_version")
        if len(fp)!=64:
            reasons.append("commit_execution_readiness_fingerprint_missing")
        elif _sha256(_canonical(material))!=fp:
            reasons.append("commit_execution_readiness_fingerprint_mismatch")
        if d.get("commit_scope")!="local_only":
            reasons.append("commit_scope_must_be_local_only")
        if int(d.get("verified_test_count") or 0)!=len(d.get("verified_test_evidence") or []):
            reasons.append("verified_test_count_mismatch")

        for key in (
            "required_test_set_exact",
            "all_required_tests_completed",
            "all_required_tests_successful",
            "all_test_evidence_hashes_valid",
            "local_commit_execution_permitted_next",
            "readiness_only",
        ):
            if d.get(key) is not True:
                reasons.append(key+"_required")

        for key in (
            "network_action_performed",
            "repository_action_performed",
            "project_command_executed",
            "code_modified",
            "commit_created",
            "push_performed",
            "merge_performed",
            "promotion_performed",
        ):
            if d.get(key) is not False:
                reasons.append(key+"_must_be_false")

        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
