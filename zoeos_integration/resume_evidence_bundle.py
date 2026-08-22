from __future__ import annotations

import hashlib
import json


class ResumeEvidenceBundleError(ValueError):
    pass


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _fingerprint(value):
    return hashlib.sha256(_canonical(value)).hexdigest()


class ResumeEvidenceBundleBuilder:
    """Combine verified resume decisions into one reusable, fingerprint-bound handoff."""

    AUTHORITY_FIELDS = (
        "execution_authorized", "repository_mutation_authorized", "network_authorized",
        "push_authorized", "merge_authorized", "release_authorized", "promotion_authorized",
    )

    @classmethod
    def _verify(cls, value, kind, fp_field, guard_field, allow_field):
        item = dict(value or {})
        fp = str(item.get(fp_field) or "")
        unsigned = dict(item); unsigned.pop(fp_field, None)
        if item.get("schema_version") != 1 or item.get("record_kind") != kind:
            return False
        if len(fp) != 64 or _fingerprint(unsigned) != fp:
            return False
        if item.get(guard_field) is not True:
            return False
        if item.get(allow_field) is not True or item.get("blockers"):
            return False
        return all(item.get(field) is False for field in cls.AUTHORITY_FIELDS)

    def build(self, plan_bound_resume, freshness_decision, *, component_version):
        if not self._verify(plan_bound_resume, "zoeos_cycle_plan_bound_resume_decision", "cycle_plan_bound_resume_fingerprint", "binding_guard_only", "resume_allowed"):
            raise ResumeEvidenceBundleError("plan_bound_resume_not_verified")
        if not self._verify(freshness_decision, "zoeos_inspection_checkpoint_freshness_decision", "inspection_checkpoint_freshness_fingerprint", "freshness_guard_only", "fresh_for_resume"):
            raise ResumeEvidenceBundleError("freshness_decision_not_verified")
        version = str(component_version or "").strip()
        if not version:
            raise ResumeEvidenceBundleError("component_version_required")
        pairs = (("source_cycle_plan_fingerprint","source_cycle_plan_fingerprint"),("source_cycle_ledger_fingerprint","source_cycle_ledger_fingerprint"),("current_snapshot_fingerprint","current_snapshot_fingerprint"),("repository_full_name","repository_full_name"),("branch","branch"),("head_sha","head_sha"),("completed_stage_count","completed_stage_count"),("next_stage_order","next_stage_order"))
        for left, right in pairs:
            if plan_bound_resume.get(left) != freshness_decision.get(right):
                raise ResumeEvidenceBundleError(f"resume_evidence_mismatch:{left}")
        bundle = {"schema_version":1,"component_version":version,"record_kind":"zoeos_resume_evidence_bundle","source_plan_bound_resume_fingerprint":plan_bound_resume["cycle_plan_bound_resume_fingerprint"],"source_freshness_decision_fingerprint":freshness_decision["inspection_checkpoint_freshness_fingerprint"],"source_cycle_plan_fingerprint":plan_bound_resume["source_cycle_plan_fingerprint"],"source_cycle_ledger_fingerprint":plan_bound_resume["source_cycle_ledger_fingerprint"],"current_snapshot_fingerprint":plan_bound_resume["current_snapshot_fingerprint"],"repository_full_name":plan_bound_resume["repository_full_name"],"branch":plan_bound_resume["branch"],"head_sha":plan_bound_resume["head_sha"],"completed_stage_count":plan_bound_resume["completed_stage_count"],"next_stage_order":plan_bound_resume["next_stage_order"],"next_stage_name":plan_bound_resume["next_stage_name"],"resume_ready":True,"required_next_action":"resume_exact_verified_stage","evidence_only":True,"execution_authorized":False,"repository_mutation_authorized":False,"network_authorized":False,"push_authorized":False,"merge_authorized":False,"release_authorized":False,"promotion_authorized":False}
        bundle["resume_evidence_bundle_fingerprint"] = _fingerprint(bundle)
        return bundle

    @classmethod
    def verify(cls, bundle):
        value = dict(bundle or {}); fp = str(value.get("resume_evidence_bundle_fingerprint") or "")
        unsigned = dict(value); unsigned.pop("resume_evidence_bundle_fingerprint", None)
        if value.get("schema_version") != 1 or value.get("record_kind") != "zoeos_resume_evidence_bundle": return False
        if len(fp) != 64 or _fingerprint(unsigned) != fp: return False
        if value.get("evidence_only") is not True or value.get("resume_ready") is not True: return False
        if value.get("required_next_action") != "resume_exact_verified_stage": return False
        if not value.get("next_stage_name") or not isinstance(value.get("next_stage_order"), int): return False
        for key in ("source_plan_bound_resume_fingerprint","source_freshness_decision_fingerprint","source_cycle_plan_fingerprint","source_cycle_ledger_fingerprint","current_snapshot_fingerprint"):
            if len(str(value.get(key) or "")) != 64: return False
        return all(value.get(field) is False for field in cls.AUTHORITY_FIELDS)
