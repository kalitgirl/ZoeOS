from __future__ import annotations
import hashlib, json

def _fp(v):
    return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()

class ExecutorOutcomeLearningHook:
    """Turn a verified executor outcome into reusable learning for the next safe ZoeOS step."""
    def learn(self, outcome, *, component_version):
        o=dict(outcome or {})
        if o.get("record_kind")!="zoeos_external_executor_outcome":
            raise ValueError("wrong_outcome_kind")
        supplied=o.get("outcome_fingerprint","")
        unsigned=dict(o); unsigned.pop("outcome_fingerprint",None)
        if len(supplied)!=64 or _fp(unsigned)!=supplied:
            raise ValueError("outcome_not_verified")
        if not component_version:
            raise ValueError("component_version_required")
        success=o.get("validation_passed") is True and o.get("rollback_used") is not True
        lesson={
            "schema_version":1,
            "component_version":component_version,
            "record_kind":"zoeos_executor_outcome_learning",
            "source_outcome_fingerprint":supplied,
            "success":success,
            "files":sorted(o.get("files") or []),
            "tests":sorted(o.get("tests") or []),
            "learned_rules":(["prefer_same_bounded_scope_when_context_matches","retain_declared_tests"] if success else ["avoid_repeating_failed_candidate_without_new_evidence","require_failure_reinspection"]),
            "next_action":"prepare_next_safe_step" if success else "reinspect_failure_before_next_candidate",
            "learning_only":True,
            "execution_authorized":False,
            "repository_mutation_authorized":False,
            "network_authorized":False,
            "push_authorized":False,
            "merge_authorized":False,
            "release_authorized":False,
        }
        lesson["learning_fingerprint"]=_fp(lesson)
        return lesson

    @staticmethod
    def verify(lesson):
        v=dict(lesson or {}); supplied=v.get("learning_fingerprint","")
        unsigned=dict(v); unsigned.pop("learning_fingerprint",None)
        return (v.get("record_kind")=="zoeos_executor_outcome_learning" and len(supplied)==64 and _fp(unsigned)==supplied and v.get("learning_only") is True and all(v.get(k) is False for k in ("execution_authorized","repository_mutation_authorized","network_authorized","push_authorized","merge_authorized","release_authorized")))
