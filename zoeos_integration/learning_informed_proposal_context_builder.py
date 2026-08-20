from __future__ import annotations
from dataclasses import dataclass, asdict
import hashlib, json

class LearningInformedProposalContextBuilderError(ValueError):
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

class LearningInformedProposalContextBuilder:
    """Combine verified self-state and learning history into read-only proposal context."""

    @staticmethod
    def _verify_self_state(state):
        s = dict(state or {})
        reasons = []
        fp = str(s.get("self_state_fingerprint") or "")
        material = dict(s)
        material.pop("self_state_fingerprint", None)
        if s.get("schema_version") != 1:
            reasons.append("self_state_schema_version")
        if len(fp) != 64:
            reasons.append("self_state_fingerprint_missing")
        elif _sha256(_canonical(material)) != fp:
            reasons.append("self_state_fingerprint_mismatch")
        if s.get("self_inspection_ready") is not True:
            reasons.append("self_inspection_ready_required")
        if not str(s.get("head_sha") or "").strip():
            reasons.append("head_sha_required")
        if not str(s.get("current_branch") or "").strip():
            reasons.append("current_branch_required")
        for key in ("project_command_executed", "repository_action_performed", "network_action_performed", "code_modified", "push_performed", "merge_performed", "promotion_performed"):
            if s.get(key) is not False:
                reasons.append(key + "_must_be_false")
        return tuple(dict.fromkeys(reasons))

    @staticmethod
    def _verify_learning_summary(summary):
        s = dict(summary or {})
        reasons = []
        fp = str(s.get("learning_summary_fingerprint") or "")
        material = dict(s)
        material.pop("learning_summary_fingerprint", None)
        if s.get("schema_version") != 1:
            reasons.append("learning_summary_schema_version")
        if len(fp) != 64:
            reasons.append("learning_summary_fingerprint_missing")
        elif _sha256(_canonical(material)) != fp:
            reasons.append("learning_summary_fingerprint_mismatch")
        if int(s.get("entry_count") or 0) <= 0:
            reasons.append("learning_entry_count_required")
        if not s.get("reusable_rules"):
            reasons.append("reusable_rules_required")
        if s.get("learning_only") is not True:
            reasons.append("learning_only_required")
        for key in ("code_modified", "repository_action_performed", "network_action_performed", "project_command_executed"):
            if s.get(key) is not False:
                reasons.append(key + "_must_be_false")
        return tuple(dict.fromkeys(reasons))

    def build(self, self_state, learning_summary, *, component_version):
        state = dict(self_state or {})
        learning = dict(learning_summary or {})
        reasons = list(self._verify_self_state(state)) + list(self._verify_learning_summary(learning))
        if not str(component_version or "").strip():
            reasons.append("component_version_required")
        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise LearningInformedProposalContextBuilderError("|".join(reasons))

        dirty = not bool(state.get("clean_repository"))
        protected = bool(state.get("protected_branch"))
        failures = int(learning.get("failure_count") or 0)
        successes = int(learning.get("success_count") or 0)
        failure_rate = round(failures / max(1, successes + failures), 6)
        blockers = []
        if protected:
            blockers.append("protected_branch")
        if dirty:
            blockers.append("dirty_repository")

        if blockers:
            permitted = False
            posture = "blocked"
            next_action = "Resolve repository-state blockers before generating a new evolution proposal."
        else:
            permitted = True
            posture = "conservative" if failure_rate >= 0.25 else "normal"
            next_action = "Generate one small reversible candidate consistent with verified reusable rules, with explicit tests and rollback."

        context = {
            "schema_version": 1,
            "component_version": str(component_version),
            "record_kind": "zoeos_learning_informed_proposal_context",
            "source_self_state_fingerprint": state["self_state_fingerprint"],
            "source_learning_summary_fingerprint": learning["learning_summary_fingerprint"],
            "head_sha": state["head_sha"],
            "current_branch": state["current_branch"],
            "clean_repository": bool(state["clean_repository"]),
            "protected_branch": protected,
            "blockers": blockers,
            "historical_success_count": successes,
            "historical_failure_count": failures,
            "historical_failure_rate": failure_rate,
            "reusable_rules": sorted(set(learning["reusable_rules"])),
            "proposal_posture": posture,
            "new_proposal_permitted": permitted,
            "next_safe_action": next_action,
            "read_only_context": True,
            "execution_authorized": False,
            "code_modified": False,
            "repository_action_performed": False,
            "network_action_performed": False,
            "project_command_executed": False,
            "commit_created": False,
            "push_performed": False,
        }
        context["proposal_context_fingerprint"] = _sha256(_canonical(context))
        return context

    @staticmethod
    def verify(context):
        c = dict(context or {})
        reasons = []
        fp = str(c.get("proposal_context_fingerprint") or "")
        material = dict(c)
        material.pop("proposal_context_fingerprint", None)
        if c.get("schema_version") != 1:
            reasons.append("schema_version")
        if len(fp) != 64:
            reasons.append("proposal_context_fingerprint_missing")
        elif _sha256(_canonical(material)) != fp:
            reasons.append("proposal_context_fingerprint_mismatch")
        if c.get("read_only_context") is not True:
            reasons.append("read_only_context_required")
        if c.get("execution_authorized") is not False:
            reasons.append("execution_authorized_must_be_false")
        for key in ("code_modified", "repository_action_performed", "network_action_performed", "project_command_executed", "commit_created", "push_performed"):
            if c.get(key) is not False:
                reasons.append(key + "_must_be_false")
        return Verification(not reasons, tuple(dict.fromkeys(reasons)))
