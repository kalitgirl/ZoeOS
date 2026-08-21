from __future__ import annotations
from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json,subprocess
class ReadinessCommitPushPreparationVerifierError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()
class ReadinessCommitPushPreparationVerifier:
    PROTECTED_BRANCHES={"main","master","production","release"}
    @staticmethod
    def _verify_receipt(r):
        r=dict(r or {}); reasons=[]; fp=str(r.get("readiness_only_commit_fingerprint") or ""); m=dict(r); m.pop("readiness_only_commit_fingerprint",None)
        if r.get("schema_version")!=1: reasons.append("commit_receipt_schema_version")
        if len(fp)!=64: reasons.append("readiness_only_commit_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("readiness_only_commit_fingerprint_mismatch")
        paths=list(r.get("committed_paths") or []); hashes=dict(r.get("committed_hashes") or {})
        if int(r.get("committed_file_count") or 0)!=len(paths): reasons.append("committed_file_count_mismatch")
        if not paths: reasons.append("committed_paths_required")
        if set(paths)!=set(hashes): reasons.append("committed_hash_map_mismatch")
        ev=list(r.get("verified_test_evidence") or [])
        if int(r.get("verified_test_count") or 0)!=len(ev): reasons.append("verified_test_count_mismatch")
        if not ev: reasons.append("verified_test_evidence_required")
        for row in ev:
            if row.get("status")!="completed": reasons.append("test_not_completed")
            if row.get("conclusion")!="success": reasons.append("test_not_successful")
            if len(str(row.get("evidence_sha256") or ""))!=64: reasons.append("test_evidence_sha256_required")
        if r.get("commit_scope")!="local_only": reasons.append("commit_scope_must_be_local_only")
        for k in ("test_evidence_required_for_commit","readiness_only_path_enforced","commit_parent_verified","committed_path_set_verified","committed_blob_hashes_verified","clean_repository_after_commit_verified","commit_created","push_preparation_permitted_next","repository_action_performed"):
            if r.get(k) is not True: reasons.append(k+"_required")
        for k in ("network_action_performed","project_command_executed","push_performed","force_push_used","merge_performed","promotion_performed"):
            if r.get(k) is not False: reasons.append(k+"_must_be_false")
        return tuple(dict.fromkeys(reasons))
    @staticmethod
    def _git(repo,*args):
        p=subprocess.run(["git",*args],cwd=str(repo),capture_output=True,text=True)
        if p.returncode: raise ReadinessCommitPushPreparationVerifierError("git_command_failed:"+" ".join(args)+":"+p.stderr.strip())
        return p.stdout.strip()
    def verify(self,receipt,repository,*,remote_name,expected_remote_url,target_branch,component_version):
        r=dict(receipt or {}); reasons=list(self._verify_receipt(r)); repo=Path(repository).expanduser().resolve()
        remote_name=str(remote_name or "").strip(); expected_remote_url=str(expected_remote_url or "").strip(); target_branch=str(target_branch or "").strip()
        if not repo.is_dir(): reasons.append("repository_directory_required")
        if not (repo/".git").exists(): reasons.append("git_repository_required")
        if not remote_name: reasons.append("remote_name_required")
        if not expected_remote_url: reasons.append("expected_remote_url_required")
        if not target_branch: reasons.append("target_branch_required")
        if target_branch in self.PROTECTED_BRANCHES: reasons.append("protected_target_branch_rejected")
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise ReadinessCommitPushPreparationVerifierError("|".join(reasons))
        if self._git(repo,"rev-parse","HEAD")!=str(r["commit_sha"]): raise ReadinessCommitPushPreparationVerifierError("local_head_mismatch")
        if self._git(repo,"branch","--show-current")!=target_branch: raise ReadinessCommitPushPreparationVerifierError("current_branch_mismatch")
        if self._git(repo,"diff","--cached","--name-only"): raise ReadinessCommitPushPreparationVerifierError("index_not_clean")
        if self._git(repo,"diff","--name-only"): raise ReadinessCommitPushPreparationVerifierError("tracked_tree_not_clean")
        if self._git(repo,"ls-files","--others","--exclude-standard"): raise ReadinessCommitPushPreparationVerifierError("untracked_files_present")
        configured=self._git(repo,"remote","get-url",remote_name)
        if configured!=expected_remote_url: raise ReadinessCommitPushPreparationVerifierError("remote_url_mismatch")
        a={"schema_version":1,"component_version":str(component_version),"record_kind":"zoeos_readiness_commit_push_preparation_authorization","source_readiness_only_commit_fingerprint":r["readiness_only_commit_fingerprint"],"candidate_id":str(r["candidate_id"]),"commit_sha":str(r["commit_sha"]),"previous_head":str(r["previous_head"]),"committed_paths":list(r["committed_paths"]),"committed_hashes":dict(r["committed_hashes"]),"verified_test_count":int(r["verified_test_count"]),"verified_test_evidence":list(r["verified_test_evidence"]),"remote_name":remote_name,"remote_url":configured,"target_branch":target_branch,"exact_local_head_verified":True,"current_branch_verified":True,"clean_repository_verified":True,"remote_identity_verified":True,"protected_target_branch_rejected":True,"non_force_push_only":True,"remote_tip_observation_required_next":True,"push_execution_authorized":False,"preparation_only":True,"network_action_performed":False,"repository_action_performed":False,"project_command_executed":False,"push_performed":False,"force_push_used":False,"merge_performed":False,"promotion_performed":False}
        a["push_preparation_fingerprint"]=_h(_c(a)); return a
    @staticmethod
    def verify_authorization(a):
        a=dict(a or {}); reasons=[]; fp=str(a.get("push_preparation_fingerprint") or ""); m=dict(a); m.pop("push_preparation_fingerprint",None)
        if a.get("schema_version")!=1: reasons.append("schema_version")
        if len(fp)!=64: reasons.append("push_preparation_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("push_preparation_fingerprint_mismatch")
        for k in ("exact_local_head_verified","current_branch_verified","clean_repository_verified","remote_identity_verified","protected_target_branch_rejected","non_force_push_only","remote_tip_observation_required_next","preparation_only"):
            if a.get(k) is not True: reasons.append(k+"_required")
        if a.get("push_execution_authorized") is not False: reasons.append("push_execution_authorized_must_be_false")
        for k in ("network_action_performed","repository_action_performed","project_command_executed","push_performed","force_push_used","merge_performed","promotion_performed"):
            if a.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
