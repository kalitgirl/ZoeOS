from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json

class SafeBaselineSelectorError(ValueError): pass

@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)

def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _sha(v): return hashlib.sha256(v).hexdigest()

class SafeBaselineSelector:
    """Advisory, fail-closed selector for the next verified ZoeOS parent."""

    def build(self,*,current_verified_parent_sha,current_verified_parent_validation_run,
              current_verified_parent_validation_number,candidates,quarantine_records,
              component_version):
        rs=[]
        parent=str(current_verified_parent_sha or "").strip()
        prun=int(current_verified_parent_validation_run or 0)
        pnum=int(current_verified_parent_validation_number or 0)
        if len(parent)!=40: rs.append("current_verified_parent_sha_required")
        if prun<=0: rs.append("current_verified_parent_validation_run_required")
        if pnum<=0: rs.append("current_verified_parent_validation_number_required")
        if not str(component_version or "").strip(): rs.append("component_version_required")

        quarantined=set(); qfps=[]
        for raw in quarantine_records or []:
            q=dict(raw or {}); fp=str(q.get("quarantine_fingerprint") or "")
            m=dict(q); m.pop("quarantine_fingerprint",None)
            if len(fp)!=64: rs.append("quarantine_fingerprint_required"); continue
            if _sha(_c(m))!=fp: rs.append("quarantine_fingerprint_mismatch"); continue
            sha=str(q.get("candidate_sha") or "")
            if len(sha)!=40: rs.append("quarantine_candidate_sha_required")
            if q.get("candidate_is_quarantined") is not True: rs.append("quarantine_flag_required")
            if q.get("candidate_is_stable") is not False: rs.append("quarantine_candidate_must_not_be_stable")
            if q.get("failed_candidate_may_be_used_as_parent") is not False: rs.append("quarantine_parent_use_must_be_false")
            if q.get("failure_conclusion")!="failure": rs.append("quarantine_failure_conclusion_required")
            quarantined.add(sha); qfps.append(fp)

        rows=[]; seen=set()
        for raw in candidates or []:
            x=dict(raw or {}); sha=str(x.get("sha") or "").strip()
            if len(sha)!=40: rs.append("candidate_sha_required"); continue
            if sha in seen: rs.append("duplicate_candidate_sha:"+sha); continue
            seen.add(sha)
            status=str(x.get("status") or "").strip()
            conclusion=str(x.get("conclusion") or "").strip()
            run=int(x.get("validation_run") or 0); num=int(x.get("validation_number") or 0)
            if run<=0: rs.append("candidate_validation_run_required:"+sha)
            if num<=0: rs.append("candidate_validation_number_required:"+sha)
            if status not in {"completed","queued","in_progress"}: rs.append("invalid_candidate_status:"+sha)
            if status!="completed" and conclusion: rs.append("incomplete_candidate_must_not_have_conclusion:"+sha)
            if status=="completed" and conclusion not in {"success","failure","cancelled","timed_out","neutral","skipped","action_required","stale"}:
                rs.append("invalid_candidate_conclusion:"+sha)
            eligible=status=="completed" and conclusion=="success" and sha not in quarantined
            rows.append({"sha":sha,"branch":str(x.get("branch") or ""),"status":status,
                         "conclusion":conclusion,"validation_run":run,"validation_number":num,
                         "quarantined":sha in quarantined,"eligible_as_verified_parent":eligible})

        rs=tuple(dict.fromkeys(rs))
        if rs: raise SafeBaselineSelectorError("|".join(rs))
        eligible=[x for x in rows if x["eligible_as_verified_parent"]]
        if not any(x["sha"]==parent for x in eligible):
            raise SafeBaselineSelectorError("current_verified_parent_missing_success_validation")
        selected=max(eligible,key=lambda x:(x["validation_number"],x["validation_run"],x["sha"]))

        out={"schema_version":1,"component_version":str(component_version),
             "decision_kind":"advisory_safe_baseline_selection",
             "current_verified_parent_sha":parent,
             "current_verified_parent_validation_run":prun,
             "current_verified_parent_validation_number":pnum,
             "selected_parent_sha":selected["sha"],
             "selected_parent_validation_run":selected["validation_run"],
             "selected_parent_validation_number":selected["validation_number"],
             "selected_parent_branch":selected["branch"],
             "candidate_facts":sorted(rows,key=lambda x:(x["validation_number"],x["validation_run"],x["sha"])),
             "quarantine_fingerprints":sorted(qfps),
             "quarantined_candidate_shas":sorted(quarantined),
             "failed_or_incomplete_candidates_are_learning_only":True,
             "quarantined_candidates_are_ineligible":True,
             "selection_requires_completed_success":True,
             "selection_advisory_only":True,
             "execution_authority":False,"staging_authority":False,"push_authority":False,
             "merge_authority":False,"promotion_authority":False,
             "claims_branch_created":False,"claims_files_modified":False,
             "claims_candidate_promoted":False}
        out["baseline_selection_fingerprint"]=_sha(_c(out))
        return out

    @staticmethod
    def verify(d):
        d=dict(d or {}); rs=[]; fp=str(d.get("baseline_selection_fingerprint") or "")
        m=dict(d); m.pop("baseline_selection_fingerprint",None)
        if d.get("schema_version")!=1: rs.append("schema_version")
        if len(fp)!=64: rs.append("baseline_selection_fingerprint_missing")
        elif _sha(_c(m))!=fp: rs.append("baseline_selection_fingerprint_mismatch")
        selected=str(d.get("selected_parent_sha") or "")
        matches=[x for x in (d.get("candidate_facts") or []) if x.get("sha")==selected]
        if len(matches)!=1: rs.append("selected_parent_must_exist_exactly_once")
        else:
            x=matches[0]
            if x.get("status")!="completed": rs.append("selected_parent_must_be_completed")
            if x.get("conclusion")!="success": rs.append("selected_parent_must_be_successful")
            if x.get("quarantined") is not False: rs.append("selected_parent_must_not_be_quarantined")
            if x.get("eligible_as_verified_parent") is not True: rs.append("selected_parent_must_be_eligible")
        if selected in set(d.get("quarantined_candidate_shas") or []): rs.append("selected_parent_cannot_be_quarantined")
        for k in ("failed_or_incomplete_candidates_are_learning_only","quarantined_candidates_are_ineligible",
                  "selection_requires_completed_success","selection_advisory_only"):
            if d.get(k) is not True: rs.append(k+"_required")
        for k in ("execution_authority","staging_authority","push_authority","merge_authority",
                  "promotion_authority","claims_branch_created","claims_files_modified","claims_candidate_promoted"):
            if d.get(k) is not False: rs.append(k+"_must_be_false")
        return Verification(not rs,tuple(dict.fromkeys(rs)))
