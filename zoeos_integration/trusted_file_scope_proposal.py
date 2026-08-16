from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
import hashlib
import json
import re

from .review_bound_hypothesis_detail_approval import (
    ReviewBoundHypothesisDetailApproval,
)

class TrustedFileScopeProposalError(ValueError):
    pass

@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()
    def to_dict(self):
        return asdict(self)

def _canonical(value):
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")

def _sha256(value):
    return hashlib.sha256(value).hexdigest()

class TrustedFileScopeProposal:
    """
    Prepare a review-only file-scope proposal from one approved v1.18 detail
    review and a fingerprint-sealed trusted scope catalog.

    The hypothesis ID selects only a predeclared scope entry. The output does
    not contain commands or patches and does not modify files.
    """

    SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,159}$")

    @staticmethod
    def _safe_rel(value):
        path = Path(str(value))
        if path.is_absolute() or ".." in path.parts:
            raise TrustedFileScopeProposalError("scope_path_escape")
        rel = path.as_posix()
        if not rel or rel == ".":
            raise TrustedFileScopeProposalError("scope_path_invalid")
        return rel

    @staticmethod
    def _verify_catalog(catalog):
        c = dict(catalog or {})
        reasons = []

        fp = str(c.get("catalog_fingerprint") or "")
        material = dict(c)
        material.pop("catalog_fingerprint", None)

        if c.get("schema_version") != 1:
            reasons.append("catalog_schema_version")
        if len(fp) != 64:
            reasons.append("catalog_fingerprint_missing")
        elif _sha256(_canonical(material)) != fp:
            reasons.append("catalog_fingerprint_mismatch")

        entries = c.get("entries")
        if not isinstance(entries, dict) or not entries:
            reasons.append("catalog_entries_required")

        if c.get("commands_allowed") is not False:
            reasons.append("catalog_commands_allowed_must_be_false")
        if c.get("patches_allowed") is not False:
            reasons.append("catalog_patches_allowed_must_be_false")
        if c.get("write_actions_allowed") is not False:
            reasons.append("catalog_write_actions_allowed_must_be_false")
        if c.get("arbitrary_paths_allowed") is not False:
            reasons.append("catalog_arbitrary_paths_allowed_must_be_false")

        return tuple(dict.fromkeys(reasons))

    def build(
        self,
        detail_review_binding,
        scope_catalog,
        *,
        component_version,
    ):
        binding = dict(detail_review_binding or {})
        catalog = dict(scope_catalog or {})

        reasons = list(
            ReviewBoundHypothesisDetailApproval.verify(binding).reasons
        )
        reasons.extend(self._verify_catalog(catalog))

        if binding.get("decision") != "approved":
            reasons.append("detail_review_decision_must_be_approved")
        if (
            binding.get("approved_for_file_scope_proposal_preparation")
            is not True
        ):
            reasons.append("file_scope_proposal_approval_required")

        hypothesis_id = str(binding.get("hypothesis_id") or "").strip()
        if not self.SAFE_ID.fullmatch(hypothesis_id):
            reasons.append("unsafe_hypothesis_id")

        entry = dict((catalog.get("entries") or {}).get(hypothesis_id) or {})
        if not entry:
            reasons.append("trusted_scope_mapping_required")

        if not str(component_version or "").strip():
            reasons.append("component_version_required")

        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise TrustedFileScopeProposalError("|".join(reasons))

        scope_id = str(entry.get("scope_id") or "").strip()
        if not scope_id:
            raise TrustedFileScopeProposalError("scope_id_required")

        files = tuple(sorted(dict.fromkeys(
            self._safe_rel(x)
            for x in (entry.get("candidate_files") or [])
        )))
        tests = tuple(sorted(dict.fromkeys(
            str(x).strip()
            for x in (entry.get("required_test_ids") or [])
            if str(x).strip()
        )))
        rationale = str(entry.get("scope_rationale") or "").strip()

        if not files:
            raise TrustedFileScopeProposalError("candidate_files_required")
        if not tests:
            raise TrustedFileScopeProposalError("required_test_ids_required")
        if not rationale:
            raise TrustedFileScopeProposalError("scope_rationale_required")

        if list(entry.get("commands") or []):
            raise TrustedFileScopeProposalError("scope_commands_must_be_empty")
        if list(entry.get("patches") or []):
            raise TrustedFileScopeProposalError("scope_patches_must_be_empty")
        if list(entry.get("write_actions") or []):
            raise TrustedFileScopeProposalError("scope_write_actions_must_be_empty")

        proposal = {
            "schema_version": 1,
            "component_version": str(component_version),
            "source": "review_bound_hypothesis_detail_approval",
            "detail_review_fingerprint":
                binding["detail_review_fingerprint"],
            "hypothesis_detail_fingerprint":
                binding["hypothesis_detail_fingerprint"],
            "review_binding_fingerprint":
                binding["review_binding_fingerprint"],
            "planner_fingerprint":
                binding["planner_fingerprint"],
            "summary_fingerprint":
                binding["summary_fingerprint"],
            "proposal_fingerprint":
                binding["proposal_fingerprint"],
            "finding_id":
                binding["finding_id"],
            "hypothesis_id":
                hypothesis_id,
            "trusted_scope_catalog_fingerprint":
                catalog["catalog_fingerprint"],
            "scope_id":
                scope_id,
            "candidate_files":
                list(files),
            "required_test_ids":
                list(tests),
            "scope_rationale":
                rationale,
            "proposal_kind":
                "reviewable_file_scope_for_fix_hypothesis",
            "proposal_only": True,
            "required_review": True,
            "advisory_only": True,
            "executable": False,
            "commands": [],
            "patches": [],
            "write_actions": [],
            "claims_files_modified": False,
            "review_required_before_scope_acceptance": True,
            "review_required_before_any_code_change": True,
            "execution_authority": False,
            "staging_authority": False,
            "push_authority": False,
            "merge_authority": False,
            "promotion_authority": False,
        }
        proposal["file_scope_proposal_fingerprint"] = _sha256(
            _canonical(proposal)
        )
        return proposal

    @staticmethod
    def verify(proposal):
        p = dict(proposal or {})
        reasons = []

        fp = str(p.get("file_scope_proposal_fingerprint") or "")
        material = dict(p)
        material.pop("file_scope_proposal_fingerprint", None)

        if p.get("schema_version") != 1:
            reasons.append("schema_version")
        if len(fp) != 64:
            reasons.append("file_scope_proposal_fingerprint_missing")
        elif _sha256(_canonical(material)) != fp:
            reasons.append("file_scope_proposal_fingerprint_mismatch")

        for key in (
            "detail_review_fingerprint",
            "hypothesis_detail_fingerprint",
            "review_binding_fingerprint",
            "planner_fingerprint",
            "summary_fingerprint",
            "proposal_fingerprint",
            "trusted_scope_catalog_fingerprint",
        ):
            if len(str(p.get(key) or "")) != 64:
                reasons.append(key + "_required")

        if p.get("proposal_only") is not True:
            reasons.append("proposal_only_required")
        if p.get("required_review") is not True:
            reasons.append("required_review_must_be_true")
        if p.get("advisory_only") is not True:
            reasons.append("advisory_only_must_be_true")
        if p.get("executable") is not False:
            reasons.append("executable_must_be_false")

        if not tuple(p.get("candidate_files") or []):
            reasons.append("candidate_files_required")
        if not tuple(p.get("required_test_ids") or []):
            reasons.append("required_test_ids_required")

        for key in ("commands", "patches", "write_actions"):
            if list(p.get(key) or []):
                reasons.append(key + "_must_be_empty")

        if p.get("claims_files_modified") is not False:
            reasons.append("claims_files_modified_must_be_false")
        if p.get("review_required_before_scope_acceptance") is not True:
            reasons.append("scope_acceptance_review_required")
        if p.get("review_required_before_any_code_change") is not True:
            reasons.append("code_change_review_required")

        for key in (
            "execution_authority",
            "staging_authority",
            "push_authority",
            "merge_authority",
            "promotion_authority",
        ):
            if p.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return Verification(not reasons, tuple(dict.fromkeys(reasons)))
