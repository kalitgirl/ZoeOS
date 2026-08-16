from __future__ import annotations

from dataclasses import dataclass, asdict
import hashlib
import json
import re

class RecurringInvestigationFindingPlannerError(ValueError):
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

class RecurringInvestigationFindingPlanner:
    """Create bounded, review-only fix-hypothesis proposals from sealed v1.14 summaries."""

    SAFE_ID = re.compile(r"^[A-Za-z0-9_.:-]{1,160}$")

    @staticmethod
    def verify_summary(summary):
        s=dict(summary or {}); reasons=[]
        expected=str(s.get("summary_fingerprint") or "")
        material=dict(s); material.pop("summary_fingerprint",None)
        if s.get("schema_version") != 1: reasons.append("summary_schema_version")
        if len(expected) != 64: reasons.append("summary_fingerprint_missing")
        elif _sha256(_canonical(material)) != expected: reasons.append("summary_fingerprint_mismatch")
        if s.get("dedupe_contract") != "dedupe_key": reasons.append("dedupe_contract_required")
        if s.get("eviction_policy") != "none_fail_closed_at_capacity": reasons.append("safe_eviction_policy_required")
        if s.get("replays_increase_recurrence") is not False: reasons.append("replay_recurrence_must_be_false")
        if s.get("next_safe_actions_are_advisory_only") is not True: reasons.append("next_safe_actions_must_be_advisory")
        for k in ("commands_executed_by_component","files_modified_by_component","github_writes_performed_by_component","execution_authority","staging_authority","push_authority","merge_authority","promotion_authority"):
            if s.get(k) is not False: reasons.append(k+"_must_be_false")
        return tuple(dict.fromkeys(reasons))

    def build(self, summary, *, max_proposals=5, component_version):
        s=dict(summary or {}); reasons=list(self.verify_summary(s))
        limit=int(max_proposals)
        if limit < 1 or limit > 20: reasons.append("max_proposals_must_be_between_1_and_20")
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        threshold=max(2,int(s.get("recurrence_threshold") or 2))
        recurring=list(s.get("recurring_confirmed_findings") or [])
        proposals=[]
        for raw in recurring:
            row=dict(raw or {})
            finding_id=str(row.get("finding_id") or "").strip()
            count=int(row.get("distinct_result_count") or 0)
            if (not self.SAFE_ID.fullmatch(finding_id)) or ".." in finding_id:
                reasons.append("unsafe_finding_id"); continue
            if count < threshold:
                reasons.append("recurring_finding_below_threshold"); continue
            investigation_ids=sorted(dict.fromkeys(str(x) for x in (row.get("investigation_ids") or []) if str(x)))
            plan_fingerprints=sorted(dict.fromkeys(str(x) for x in (row.get("plan_fingerprints") or []) if str(x)))
            if not investigation_ids: reasons.append("investigation_ids_required"); continue
            if len(plan_fingerprints) < threshold: reasons.append("distinct_plan_fingerprints_required"); continue
            proposal_id="fix-hypothesis-"+_sha256(_canonical({
                "summary_fingerprint":s["summary_fingerprint"],
                "finding_id":finding_id,
                "distinct_result_count":count,
                "plan_fingerprints":plan_fingerprints,
            }))[:16]
            proposals.append({
                "proposal_id":proposal_id,
                "proposal_kind":"review_fix_hypothesis_for_recurring_confirmed_investigation_finding",
                "source":"bounded_v114_investigation_learning_summary",
                "summary_fingerprint":s["summary_fingerprint"],
                "finding_id":finding_id,
                "distinct_result_count":count,
                "investigation_ids":investigation_ids,
                "plan_fingerprints":plan_fingerprints,
                "latest_evidence":str(row.get("latest_evidence") or ""),
                "recommended_review_action":"prepare a bounded fix hypothesis for review",
                "required_review":True,
                "advisory_only":True,
                "executable":False,
                "commands":[],
                "touched_files":[],
                "execution_authority":False,
                "staging_authority":False,
                "push_authority":False,
                "merge_authority":False,
                "promotion_authority":False,
            })
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise RecurringInvestigationFindingPlannerError("|".join(reasons))
        proposals.sort(key=lambda x:(-x["distinct_result_count"],x["proposal_id"]))
        proposals=proposals[:limit]
        result={
            "schema_version":1,
            "component_version":str(component_version),
            "summary_fingerprint":s["summary_fingerprint"],
            "recurrence_threshold":threshold,
            "max_proposals":limit,
            "candidate_count":len(recurring),
            "proposal_count":len(proposals),
            "proposals":proposals,
            "nonconfirmed_findings_ignored":True,
            "replay_recurrence_inherited_as_false":True,
            "required_review":True,
            "advisory_only":True,
            "execution_authority":False,
            "staging_authority":False,
            "push_authority":False,
            "merge_authority":False,
            "promotion_authority":False,
        }
        result["planner_fingerprint"]=_sha256(_canonical(result))
        return result

    @staticmethod
    def verify(result):
        r=dict(result or {}); reasons=[]
        expected=str(r.get("planner_fingerprint") or "")
        material=dict(r); material.pop("planner_fingerprint",None)
        if r.get("schema_version") != 1: reasons.append("schema_version")
        if len(expected) != 64: reasons.append("planner_fingerprint_missing")
        elif _sha256(_canonical(material)) != expected: reasons.append("planner_fingerprint_mismatch")
        if r.get("nonconfirmed_findings_ignored") is not True: reasons.append("nonconfirmed_findings_must_be_ignored")
        if r.get("replay_recurrence_inherited_as_false") is not True: reasons.append("replay_contract_required")
        if r.get("required_review") is not True: reasons.append("required_review_must_be_true")
        if r.get("advisory_only") is not True: reasons.append("advisory_only_must_be_true")
        proposals=list(r.get("proposals") or [])
        if len(proposals) != int(r.get("proposal_count") or 0): reasons.append("proposal_count_mismatch")
        if len(proposals) > int(r.get("max_proposals") or 0): reasons.append("proposal_limit_exceeded")
        for p in proposals:
            p=dict(p or {})
            if p.get("required_review") is not True: reasons.append("proposal_review_required")
            if p.get("advisory_only") is not True: reasons.append("proposal_must_be_advisory")
            if p.get("executable") is not False: reasons.append("proposal_must_be_non_executable")
            if list(p.get("commands") or []): reasons.append("proposal_commands_must_be_empty")
            if list(p.get("touched_files") or []): reasons.append("proposal_touched_files_must_be_empty")
            for k in ("execution_authority","staging_authority","push_authority","merge_authority","promotion_authority"):
                if p.get(k) is not False: reasons.append("proposal_"+k+"_must_be_false")
        for k in ("execution_authority","staging_authority","push_authority","merge_authority","promotion_authority"):
            if r.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
