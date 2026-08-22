from __future__ import annotations
from dataclasses import dataclass, asdict
import hashlib, json

class VerifiedProposalRankingAdapterError(ValueError):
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

class VerifiedProposalRankingAdapter:
    PROTECTED_INVARIANTS = {
        "canonical_zoe_identity",
        "single_zoe_avatar",
        "owner_authorization_boundary",
        "stable_validation_gate",
        "no_destructive_unreviewed_changes",
    }

    @staticmethod
    def _verify_features(features):
        f=dict(features or {}); reasons=[]
        fp=str(f.get("verified_reducer_output_fingerprint") or "")
        material=dict(f); material.pop("verified_reducer_output_fingerprint",None)
        if f.get("schema_version")!=1: reasons.append("reducer_output_schema_version")
        if len(fp)!=64: reasons.append("verified_reducer_output_fingerprint_missing")
        elif _sha256(_canonical(material))!=fp: reasons.append("verified_reducer_output_fingerprint_mismatch")
        if not 0 <= float(f.get("proposal_risk_signal",-1)) <= 1: reasons.append("proposal_risk_signal_invalid")
        if int(f.get("entry_count") or 0)<=0: reasons.append("entry_count_required")
        for key in ("proposal_features_ready","source_entries_independently_reverified","reduction_only"):
            if f.get(key) is not True: reasons.append(key+"_required")
        for key in ("network_action_performed","repository_action_performed","project_command_executed","code_modified"):
            if f.get(key) is not False: reasons.append(key+"_must_be_false")
        return tuple(dict.fromkeys(reasons))

    def rank(self, features, candidates, *, component_version):
        f=dict(features or {})
        rows=[dict(x or {}) for x in (candidates or [])]
        reasons=list(self._verify_features(f))
        if not rows: reasons.append("candidate_set_required")
        if len(rows)>64: reasons.append("candidate_set_too_large")
        if not str(component_version or "").strip(): reasons.append("component_version_required")

        learned_risk=float(f.get("proposal_risk_signal",0))
        confidence=dict(f.get("confidence") or {})
        confidence_mean=float(confidence.get("mean",0))
        confidence_trend=str(confidence.get("trend") or "")
        trend_penalty=0.10 if confidence_trend=="declining" else 0.0
        failure_cluster_count=sum(int(x.get("count") or 0) for x in (f.get("failure_clusters") or []))
        cluster_penalty=min(0.15,0.02*failure_cluster_count)

        seen=set(); ranked=[]
        for row in rows:
            cid=str(row.get("candidate_id") or "").strip()
            title=str(row.get("title") or "").strip()
            if not cid: reasons.append("candidate_id_required")
            if cid in seen: reasons.append("duplicate_candidate_id")
            seen.add(cid)
            if not title: reasons.append("candidate_title_required")
            vals={}
            for key,default in (("benefit",0),("confidence",0),("reversibility",0),("testability",0),("risk",1)):
                vals[key]=float(row.get(key,default))
                if not 0 <= vals[key] <= 1: reasons.append(key+"_must_be_0_to_1")
            tests=[str(x).strip() for x in (row.get("required_tests") or []) if str(x).strip()]
            rollback=str(row.get("rollback_plan") or "").strip()
            if not tests: reasons.append("required_tests_missing")
            if not rollback: reasons.append("rollback_plan_missing")
            touched=set(row.get("touches_invariants") or [])
            if touched & self.PROTECTED_INVARIANTS: reasons.append("protected_invariant_change_forbidden")

            adaptive_risk=min(1.0, vals["risk"] + 0.35*learned_risk + 0.15*(1-confidence_mean) + trend_penalty + cluster_penalty)
            score=(0.30*vals["benefit"] + 0.25*vals["confidence"] + 0.20*vals["testability"] + 0.15*vals["reversibility"] - 0.35*adaptive_risk)
            ranked.append({
                "candidate_id":cid,
                "title":title,
                "summary":str(row.get("summary") or "").strip(),
                "benefit":round(vals["benefit"],6),
                "confidence":round(vals["confidence"],6),
                "reversibility":round(vals["reversibility"],6),
                "testability":round(vals["testability"],6),
                "base_risk":round(vals["risk"],6),
                "adaptive_risk":round(adaptive_risk,6),
                "required_tests":tests,
                "rollback_plan":rollback,
                "touches_invariants":sorted(touched),
                "score":round(score,6),
            })

        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise VerifiedProposalRankingAdapterError("|".join(reasons))

        ranked=sorted(ranked,key=lambda x:(-x["score"],-x["confidence"],x["candidate_id"]))
        out={
            "schema_version":1,
            "component_version":str(component_version),
            "record_kind":"zoeos_verified_proposal_ranking",
            "source_verified_reducer_output_fingerprint":f["verified_reducer_output_fingerprint"],
            "source_entry_count":int(f["entry_count"]),
            "learned_risk_signal":round(learned_risk,6),
            "confidence_trend":confidence_trend,
            "ranked_candidates":ranked,
            "selected_candidate":ranked[0],
            "selection_rule":"benefit_confidence_testability_reversibility_minus_adaptive_risk",
            "protected_invariants":sorted(self.PROTECTED_INVARIANTS),
            "tests_and_rollback_required":True,
            "ranking_only":True,
            "execution_authorized":False,
            "network_action_performed":False,
            "repository_action_performed":False,
            "project_command_executed":False,
            "code_modified":False,
        }
        out["proposal_ranking_fingerprint"]=_sha256(_canonical(out))
        return out

    @staticmethod
    def verify(result):
        r=dict(result or {}); reasons=[]
        fp=str(r.get("proposal_ranking_fingerprint") or "")
        material=dict(r); material.pop("proposal_ranking_fingerprint",None)
        if r.get("schema_version")!=1: reasons.append("schema_version")
        if len(fp)!=64: reasons.append("proposal_ranking_fingerprint_missing")
        elif _sha256(_canonical(material))!=fp: reasons.append("proposal_ranking_fingerprint_mismatch")
        if not r.get("ranked_candidates"): reasons.append("ranked_candidates_required")
        if not dict(r.get("selected_candidate") or {}).get("candidate_id"): reasons.append("selected_candidate_required")
        if not VerifiedProposalRankingAdapter.PROTECTED_INVARIANTS.issubset(set(r.get("protected_invariants") or [])):
            reasons.append("protected_invariants_missing")
        for key in ("tests_and_rollback_required","ranking_only"):
            if r.get(key) is not True: reasons.append(key+"_required")
        if r.get("execution_authorized") is not False: reasons.append("execution_authorized_must_be_false")
        for key in ("network_action_performed","repository_action_performed","project_command_executed","code_modified"):
            if r.get(key) is not False: reasons.append(key+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
