
from __future__ import annotations
from dataclasses import dataclass, asdict
import hashlib, json

class EvolutionReductionProposalBridgeError(ValueError):
    pass

@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()
    def to_dict(self):
        return asdict(self)

def _canonical(v):
    return json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

def _sha(v):
    return hashlib.sha256(v).hexdigest()

class EvolutionReductionProposalBridge:
    PROTECTED_INVARIANTS = {
        "canonical_zoe_identity",
        "single_zoe_avatar",
        "owner_authorization_boundary",
        "stable_validation_gate",
        "no_destructive_unreviewed_changes",
    }

    @staticmethod
    def _verify_reduction(r):
        r=dict(r or {}); reasons=[]
        fp=str(r.get("evolution_reduction_fingerprint") or "")
        material=dict(r); material.pop("evolution_reduction_fingerprint", None)
        if r.get("schema_version") != 1: reasons.append("reduction_schema_version")
        if len(fp) != 64: reasons.append("reduction_fingerprint_missing")
        elif _sha(_canonical(material)) != fp: reasons.append("reduction_fingerprint_mismatch")
        if int(r.get("journal_entry_count") or 0) <= 0: reasons.append("journal_entry_count_required")
        if not r.get("journal_fingerprints"): reasons.append("journal_fingerprints_required")
        risk=float(r.get("proposal_risk_signal", -1))
        if not 0 <= risk <= 1: reasons.append("proposal_risk_signal_invalid")
        for key in ("reducer_output_is_advisory_only","requires_independent_proposal_validation"):
            if r.get(key) is not True: reasons.append(key+"_required")
        for key in ("repository_action_performed","code_modified","project_command_executed","branch_created","staging_performed","commit_created","push_performed","merge_performed","promotion_performed"):
            if r.get(key) is not False: reasons.append(key+"_must_be_false")
        return tuple(dict.fromkeys(reasons))

    def build(self, reduction, candidates, *, component_version):
        reduction=dict(reduction or {})
        rows=[dict(x or {}) for x in (candidates or [])]
        reasons=list(self._verify_reduction(reduction))
        if not rows: reasons.append("candidate_set_required")
        if len(rows) > 64: reasons.append("candidate_set_too_large")
        if not str(component_version or "").strip(): reasons.append("component_version_required")

        learned_risk=float(reduction.get("proposal_risk_signal",0))
        conf=dict(reduction.get("confidence") or {})
        conf_mean=float(conf.get("mean",0))
        conf_trend=str(conf.get("trend") or "")
        trend_penalty=0.12 if conf_trend=="declining" else 0.0
        failure_cluster_count=sum(int(x.get("count") or 0) for x in reduction.get("failure_clusters") or [])
        cluster_penalty=min(0.15,0.02*failure_cluster_count)

        normalized=[]; seen=set()
        for row in rows:
            cid=str(row.get("candidate_id") or "").strip()
            title=str(row.get("title") or "").strip()
            if not cid: reasons.append("candidate_id_required")
            if cid in seen: reasons.append("duplicate_candidate_id")
            seen.add(cid)
            if not title: reasons.append("candidate_title_required")

            benefit=float(row.get("benefit",0))
            confidence=float(row.get("confidence",0))
            reversibility=float(row.get("reversibility",0))
            testability=float(row.get("testability",0))
            base_risk=float(row.get("risk",1))
            for name,value in (("benefit",benefit),("confidence",confidence),("reversibility",reversibility),("testability",testability),("risk",base_risk)):
                if not 0 <= value <= 1: reasons.append(name+"_must_be_0_to_1")

            tests=[str(x).strip() for x in (row.get("required_tests") or []) if str(x).strip()]
            rollback=str(row.get("rollback_plan") or "").strip()
            if not tests: reasons.append("required_tests_missing")
            if not rollback: reasons.append("rollback_plan_missing")

            touched=set(row.get("touches_invariants") or [])
            if touched & self.PROTECTED_INVARIANTS:
                reasons.append("protected_invariant_change_forbidden")

            adaptive_risk=min(1.0, base_risk + 0.35*learned_risk + 0.15*(1-conf_mean) + trend_penalty + cluster_penalty)
            score=0.30*benefit + 0.25*confidence + 0.20*testability + 0.15*reversibility - 0.35*adaptive_risk
            normalized.append({
                "candidate_id":cid,
                "title":title,
                "summary":str(row.get("summary") or "").strip(),
                "benefit":round(benefit,6),
                "confidence":round(confidence,6),
                "reversibility":round(reversibility,6),
                "testability":round(testability,6),
                "base_risk":round(base_risk,6),
                "adaptive_risk":round(adaptive_risk,6),
                "required_tests":tests,
                "rollback_plan":rollback,
                "touches_invariants":sorted(touched),
                "score":round(score,6),
            })

        reasons=tuple(dict.fromkeys(reasons))
        if reasons:
            raise EvolutionReductionProposalBridgeError("|".join(reasons))

        selected=max(normalized,key=lambda x:(x["score"],x["confidence"],x["candidate_id"]))
        result={
            "schema_version":1,
            "component_version":str(component_version),
            "record_kind":"zoeos_evolution_reduction_proposal_bridge",
            "evolution_reduction_fingerprint":reduction["evolution_reduction_fingerprint"],
            "journal_entry_count":int(reduction["journal_entry_count"]),
            "learned_features":{
                "proposal_risk_signal":round(learned_risk,6),
                "confidence_mean":round(conf_mean,6),
                "confidence_trend":conf_trend,
                "failure_cluster_count":failure_cluster_count,
            },
            "selected_candidate":selected,
            "selection_rule":"bounded_benefit_confidence_testability_reversibility_minus_reduction_adaptive_risk",
            "raw_journal_not_required_by_bridge":True,
            "reduction_must_be_verified":True,
            "protected_invariants":sorted(self.PROTECTED_INVARIANTS),
            "requires_tests_and_rollback":True,
            "requires_independent_validation_before_execution":True,
            "proposal_only":True,
            "repository_action_performed":False,
            "code_modified":False,
            "project_command_executed":False,
            "branch_created":False,
            "staging_performed":False,
            "commit_created":False,
            "push_performed":False,
            "merge_performed":False,
            "promotion_performed":False,
        }
        result["evolution_reduction_proposal_fingerprint"]=_sha(_canonical(result))
        return result

    @staticmethod
    def verify(result):
        r=dict(result or {}); reasons=[]
        fp=str(r.get("evolution_reduction_proposal_fingerprint") or "")
        material=dict(r); material.pop("evolution_reduction_proposal_fingerprint",None)
        if r.get("schema_version") != 1: reasons.append("schema_version")
        if len(fp) != 64: reasons.append("proposal_fingerprint_missing")
        elif _sha(_canonical(material)) != fp: reasons.append("proposal_fingerprint_mismatch")
        if len(str(r.get("evolution_reduction_fingerprint") or "")) != 64: reasons.append("reduction_fingerprint_required")
        if not dict(r.get("selected_candidate") or {}).get("candidate_id"): reasons.append("selected_candidate_required")
        if not EvolutionReductionProposalBridge.PROTECTED_INVARIANTS.issubset(set(r.get("protected_invariants") or [])):
            reasons.append("protected_invariants_missing")
        for key in ("raw_journal_not_required_by_bridge","reduction_must_be_verified","requires_tests_and_rollback","requires_independent_validation_before_execution","proposal_only"):
            if r.get(key) is not True: reasons.append(key+"_required")
        for key in ("repository_action_performed","code_modified","project_command_executed","branch_created","staging_performed","commit_created","push_performed","merge_performed","promotion_performed"):
            if r.get(key) is not False: reasons.append(key+"_must_be_false")
        return Verification(not reasons, tuple(dict.fromkeys(reasons)))
