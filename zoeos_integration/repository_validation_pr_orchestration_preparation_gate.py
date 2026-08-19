from __future__ import annotations
from dataclasses import dataclass, asdict
import hashlib, json, re

class RepositoryValidationPROrchestrationPreparationGateError(ValueError):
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

class RepositoryValidationPROrchestrationPreparationGate:
    """Prepare exact-head validation and draft-PR metadata without executing network or merge actions."""
    PROTECTED_BASES = {"main", "master", "production", "release"}

    @staticmethod
    def _verify_push_receipt(receipt):
        r = dict(receipt or {})
        reasons = []
        fp = str(r.get("guarded_push_fingerprint") or "")
        material = dict(r)
        material.pop("guarded_push_fingerprint", None)
        if r.get("schema_version") != 1:
            reasons.append("push_receipt_schema_version")
        if len(fp) != 64:
            reasons.append("guarded_push_fingerprint_missing")
        elif _sha256(_canonical(material)) != fp:
            reasons.append("guarded_push_fingerprint_mismatch")
        for key in ("push_performed", "remote_tip_verified", "non_force_push_verified",
                    "remote_branch_deletion_not_used", "repository_clean_after_push_verified"):
            if r.get(key) is not True:
                reasons.append(key + "_required")
        for key in ("force_push_used", "merge_performed", "promotion_performed"):
            if r.get(key) is not False:
                reasons.append(key + "_must_be_false")
        for key in ("commit_sha", "previous_head", "remote_name", "remote_url", "target_branch"):
            if not str(r.get(key) or "").strip():
                reasons.append(key + "_required")
        if r.get("remote_tip_after_push") != r.get("commit_sha"):
            reasons.append("remote_tip_after_push_mismatch")
        return tuple(dict.fromkeys(reasons))

    @staticmethod
    def _clean_branch(value):
        branch = str(value or "").strip()
        if not branch or branch.startswith("/") or branch.endswith("/") or ".." in branch:
            raise RepositoryValidationPROrchestrationPreparationGateError("branch_name_invalid")
        if not re.fullmatch(r"[A-Za-z0-9._/-]+", branch):
            raise RepositoryValidationPROrchestrationPreparationGateError("branch_name_invalid")
        return branch

    def prepare(self, push_receipt, *, repository_full_name, base_branch, workflow_name, component_version):
        r = dict(push_receipt or {})
        reasons = list(self._verify_push_receipt(r))
        repo = str(repository_full_name or "").strip()
        workflow = str(workflow_name or "").strip()

        if not re.fullmatch(r"[^/\s]+/[^/\s]+", repo):
            reasons.append("repository_full_name_invalid")
        if not workflow:
            reasons.append("workflow_name_required")
        if not str(component_version or "").strip():
            reasons.append("component_version_required")

        try:
            head = self._clean_branch(r.get("target_branch"))
        except RepositoryValidationPROrchestrationPreparationGateError as exc:
            reasons.append(str(exc))
            head = ""
        try:
            base = self._clean_branch(base_branch)
        except RepositoryValidationPROrchestrationPreparationGateError as exc:
            reasons.append(str(exc))
            base = ""

        if head == base:
            reasons.append("head_must_differ_from_base")
        if head in self.PROTECTED_BASES:
            reasons.append("protected_head_branch_rejected")

        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise RepositoryValidationPROrchestrationPreparationGateError("|".join(reasons))

        sha = str(r["commit_sha"])
        packet = {
            "schema_version": 1,
            "component_version": str(component_version),
            "record_kind": "zoeos_repository_validation_pr_orchestration_preparation",
            "guarded_push_fingerprint": r["guarded_push_fingerprint"],
            "repository_full_name": repo,
            "remote_name": str(r["remote_name"]),
            "remote_url": str(r["remote_url"]),
            "base_branch": base,
            "head_branch": head,
            "exact_head_sha": sha,
            "previous_head": str(r["previous_head"]),
            "workflow_name": workflow,
            "validation_required_on_exact_head": True,
            "validation_success_required_before_merge": True,
            "pr_required": True,
            "pr_title": f"Zoe Cognitive Core {component_version} — repository validation orchestration",
            "pr_body": (
                f"Validate exact head `{sha}` from `{head}` into `{base}`. "
                "Validation must succeed on this exact head before any merge or promotion."
            ),
            "draft_pr_recommended": True,
            "merge_permitted_by_packet": False,
            "promotion_permitted_by_packet": False,
            "release_permitted_by_packet": False,
            "force_push_permitted": False,
            "branch_deletion_permitted": False,
            "orchestration_preparation_only": True,
            "network_action_performed": False,
            "repository_action_performed": False,
            "pr_created": False,
            "workflow_triggered": False,
            "merge_performed": False,
            "promotion_performed": False,
        }
        packet["orchestration_preparation_fingerprint"] = _sha256(_canonical(packet))
        return packet

    @staticmethod
    def verify(packet):
        p = dict(packet or {})
        reasons = []
        fp = str(p.get("orchestration_preparation_fingerprint") or "")
        material = dict(p)
        material.pop("orchestration_preparation_fingerprint", None)
        if p.get("schema_version") != 1:
            reasons.append("schema_version")
        if len(fp) != 64:
            reasons.append("orchestration_preparation_fingerprint_missing")
        elif _sha256(_canonical(material)) != fp:
            reasons.append("orchestration_preparation_fingerprint_mismatch")
        if len(str(p.get("exact_head_sha") or "")) != 40:
            reasons.append("exact_head_sha_invalid")
        if p.get("head_branch") == p.get("base_branch"):
            reasons.append("head_must_differ_from_base")
        for key in ("validation_required_on_exact_head", "validation_success_required_before_merge",
                    "pr_required", "draft_pr_recommended", "orchestration_preparation_only"):
            if p.get(key) is not True:
                reasons.append(key + "_required")
        for key in ("merge_permitted_by_packet", "promotion_permitted_by_packet", "release_permitted_by_packet",
                    "force_push_permitted", "branch_deletion_permitted", "network_action_performed",
                    "repository_action_performed", "pr_created", "workflow_triggered",
                    "merge_performed", "promotion_performed"):
            if p.get(key) is not False:
                reasons.append(key + "_must_be_false")
        return Verification(not reasons, tuple(dict.fromkeys(reasons)))
