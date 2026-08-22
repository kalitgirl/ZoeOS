from __future__ import annotations
import hashlib, json

class CycleOutcomeLearningBridgeError(ValueError):
    pass

def _canonical(v):
    return json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

def _fp(v):
    return hashlib.sha256(_canonical(v)).hexdigest()

class CycleOutcomeLearningBridge:
    """Convert a verified successful cycle outcome into reusable evolution-learning context."""

    @staticmethod
    def verify_outcome(outcome):
        v=dict(outcome or {})
        fp=str(v.get("verified_cycle_outcome_fingerprint") or "")
        u=dict(v); u.pop("verified_cycle_outcome_fingerprint", None)
        if v.get("schema_version") != 1 or v.get("record_kind") != "zoeos_verified_cycle_outcome_summary":
            return False
        if len(fp) != 64 or _fp(u) != fp:
            return False
        if v.get("summary_only") is not True or v.get("all_stages_successful") is not True:
            return False
        n=v.get("stage_count"); c=v.get("completed_stage_count")
        rows=list(v.get("stage_results") or [])
        if not isinstance(n,int) or n <= 0 or c != n or len(rows) != n:
            return False
        if [r.get("stage_order") for r in rows] != list(range(1,n+1)):
            return False
        if any(r.get("success") is not True for r in rows):
            return False
        if any(len(str(r.get("result_fingerprint") or "")) != 64 for r in rows):
            return False
        return all(v.get(k) is False for k in (
            "execution_authorized","repository_mutation_authorized","network_authorized",
            "project_command_authorized","push_authorized","merge_authorized",
            "release_authorized","promotion_authorized"
        ))

    def build(self, outcome, *, component_version):
        if not self.verify_outcome(outcome):
            raise CycleOutcomeLearningBridgeError("cycle_outcome_not_verified")
        version=str(component_version or "").strip()
        if not version:
            raise CycleOutcomeLearningBridgeError("component_version_required")

        stage_rules=[f"preserve_successful_stage:{row['stage_name']}" for row in outcome["stage_results"]]
        carried=sorted({str(x).strip() for x in outcome.get("learned_rules_carried_forward", []) if str(x).strip()})
        reusable=sorted(set(carried + stage_rules + [
            "prefer_verified_full_cycle_patterns_when_project_context_matches",
            "require_fresh_inspection_before_reusing_cycle_outcomes",
        ]))

        summary={
            "schema_version":1,
            "component_version":version,
            "record_kind":"zoeos_verified_evolution_learning_summary",
            "entry_count":1,
            "success_count":1,
            "failure_count":0,
            "reusable_rules":reusable,
            "source_entry_fingerprints":[outcome["verified_cycle_outcome_fingerprint"]],
            "next_step_guidance":"Start with fresh project inspection, then prefer previously successful full-cycle stage patterns only when current context and evidence match.",
            "source_kind":"verified_cycle_outcome",
            "learning_only":True,
            "execution_authorized":False,
            "code_modified":False,
            "repository_action_performed":False,
            "network_action_performed":False,
            "project_command_executed":False,
        }
        summary["learning_summary_fingerprint"]=_fp(summary)
        return summary

    @staticmethod
    def verify(summary):
        v=dict(summary or {})
        fp=str(v.get("learning_summary_fingerprint") or "")
        u=dict(v); u.pop("learning_summary_fingerprint", None)
        if v.get("schema_version") != 1 or v.get("record_kind") != "zoeos_verified_evolution_learning_summary":
            return False
        if len(fp) != 64 or _fp(u) != fp:
            return False
        if v.get("entry_count") != 1 or v.get("success_count") != 1 or v.get("failure_count") != 0:
            return False
        if len(v.get("source_entry_fingerprints") or []) != 1:
            return False
        if not v.get("reusable_rules") or v.get("source_kind") != "verified_cycle_outcome":
            return False
        if v.get("learning_only") is not True:
            return False
        return all(v.get(k) is False for k in (
            "execution_authorized","code_modified","repository_action_performed",
            "network_action_performed","project_command_executed"
        ))
