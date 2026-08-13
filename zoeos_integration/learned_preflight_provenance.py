from __future__ import annotations

from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json

SCHEMA_VERSION=1

class LearnedPreflightProvenanceError(ValueError):
    pass

@dataclass(frozen=True)
class LearnedPreflightProvenanceVerification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self):
        return asdict(self)

def _canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf-8")

def _sha256(value):
    return hashlib.sha256(value).hexdigest()

class LearnedPreflightProvenance:
    """Seal the exact lineage of a successful v0.56 learned-recipe preflight."""

    @staticmethod
    def _safe_rel(value):
        path=Path(str(value))
        if path.is_absolute() or ".." in path.parts:
            raise LearnedPreflightProvenanceError("provenance_path_escape")
        rel=path.as_posix()
        if not rel or rel==".":
            raise LearnedPreflightProvenanceError("provenance_path_invalid")
        return rel

    @staticmethod
    def _recipe_fingerprint(recipe):
        recipe=dict(recipe or {})
        material={
            "proposal_id":str(recipe.get("proposal_id") or ""),
            "touched_files":sorted(dict.fromkeys(LearnedPreflightProvenance._safe_rel(x) for x in (recipe.get("touched_files") or []))),
            "required_tests":sorted(dict.fromkeys(str(x).strip() for x in (recipe.get("required_tests") or []) if str(x).strip())),
        }
        return _sha256(_canonical(material))

    def build(self,result,*,baseline_commit,component_version):
        result=dict(result or {})
        reasons=[]
        if result.get("learned_recipe_preflight") is not True: reasons.append("learned_recipe_preflight_required")
        if result.get("execution_authority") is not False: reasons.append("execution_authority_must_be_false")
        if result.get("ready_to_stage") is not True: reasons.append("preflight_not_ready")

        planner=dict(result.get("planner") or {})
        proposal=dict(planner.get("recommended") or {})
        recipe=dict(result.get("recipe") or {})
        preflight=dict(result.get("preflight") or {})
        report=dict(preflight.get("report") or {})
        plan=dict(preflight.get("plan") or {})

        original_id=str(result.get("original_learned_proposal_id") or "")
        learned_recipe_fp=str(result.get("learned_recipe_fingerprint") or "")
        learned_failure_key=str(result.get("learned_failure_key") or "")
        catalog_fp=str(result.get("catalog_fingerprint") or "")

        if not original_id: reasons.append("original_learned_proposal_id_required")
        if len(learned_recipe_fp)!=64: reasons.append("learned_recipe_fingerprint_required")
        if not learned_failure_key: reasons.append("learned_failure_key_required")
        if len(catalog_fp)!=64: reasons.append("catalog_fingerprint_required")

        if proposal.get("reviewed_binding_applied") is not True: reasons.append("reviewed_binding_required")
        if str(proposal.get("original_learned_proposal_id") or "")!=original_id: reasons.append("learned_proposal_lineage_mismatch")
        if str(proposal.get("reviewed_binding_recipe_fingerprint") or "")!=learned_recipe_fp: reasons.append("learned_recipe_lineage_mismatch")
        if str(proposal.get("reviewed_binding_failure_key") or "")!=learned_failure_key: reasons.append("learned_failure_lineage_mismatch")
        if proposal.get("executable") is True: reasons.append("proposal_must_be_advisory")

        sealed_proposal_id=str(recipe.get("proposal_id") or "")
        if not sealed_proposal_id: reasons.append("sealed_recipe_proposal_id_required")
        if str(proposal.get("proposal_id") or "")!=sealed_proposal_id: reasons.append("proposal_recipe_id_mismatch")
        if str(plan.get("proposal_id") or "")!=sealed_proposal_id: reasons.append("plan_recipe_id_mismatch")

        recipe_files=tuple(sorted(dict.fromkeys(self._safe_rel(x) for x in (recipe.get("touched_files") or []))))
        plan_files=tuple(sorted(dict.fromkeys(self._safe_rel(x) for x in (plan.get("touched_files") or []))))
        if not recipe_files: reasons.append("recipe_files_required")
        if recipe_files!=plan_files: reasons.append("recipe_plan_files_mismatch")

        recipe_tests=tuple(sorted(dict.fromkeys(str(x) for x in (recipe.get("required_tests") or []))))
        plan_tests=tuple(sorted(dict.fromkeys(str(x) for x in (plan.get("required_tests") or []))))
        if not recipe_tests: reasons.append("recipe_tests_required")
        if recipe_tests!=plan_tests: reasons.append("recipe_plan_tests_mismatch")

        if report.get("ready_to_stage") is not True: reasons.append("preflight_report_not_ready")
        snapshot_fp=str(report.get("snapshot_fingerprint") or "")
        plan_fp=str(report.get("plan_fingerprint") or "")
        if len(snapshot_fp)!=64: reasons.append("snapshot_fingerprint_required")
        if len(plan_fp)!=64: reasons.append("plan_fingerprint_required")
        if not str(baseline_commit or ""): reasons.append("baseline_commit_required")
        if not str(component_version or ""): reasons.append("component_version_required")

        reasons=tuple(dict.fromkeys(reasons))
        if reasons:
            raise LearnedPreflightProvenanceError("|".join(reasons))

        record={
            "schema_version":SCHEMA_VERSION,
            "component_version":str(component_version),
            "baseline_commit":str(baseline_commit),
            "original_learned_proposal_id":original_id,
            "learned_recipe_fingerprint":learned_recipe_fp,
            "learned_failure_key":learned_failure_key,
            "sealed_recipe_proposal_id":sealed_proposal_id,
            "catalog_fingerprint":catalog_fp,
            "sealed_recipe_fingerprint":self._recipe_fingerprint(recipe),
            "snapshot_fingerprint":snapshot_fp,
            "plan_fingerprint":plan_fp,
            "touched_files":list(recipe_files),
            "required_tests":list(recipe_tests),
            "preflight_ready_to_stage":True,
            "execution_authority":False,
            "staging_authority":False,
            "push_authority":False,
            "merge_authority":False,
            "promotion_authority":False,
        }
        record["provenance_fingerprint"]=_sha256(_canonical(record))
        return record

    @staticmethod
    def verify(record):
        record=dict(record or {})
        reasons=[]
        expected=str(record.get("provenance_fingerprint") or "")
        material=dict(record); material.pop("provenance_fingerprint",None)
        if record.get("schema_version")!=SCHEMA_VERSION: reasons.append("schema_version")
        if len(expected)!=64: reasons.append("provenance_fingerprint_missing")
        elif _sha256(_canonical(material))!=expected: reasons.append("provenance_fingerprint_mismatch")
        for key in ("execution_authority","staging_authority","push_authority","merge_authority","promotion_authority"):
            if record.get(key) is not False: reasons.append(key+"_must_be_false")
        if record.get("preflight_ready_to_stage") is not True: reasons.append("preflight_ready_required")
        if len(str(record.get("learned_recipe_fingerprint") or ""))!=64: reasons.append("learned_recipe_fingerprint_required")
        if len(str(record.get("catalog_fingerprint") or ""))!=64: reasons.append("catalog_fingerprint_required")
        if len(str(record.get("sealed_recipe_fingerprint") or ""))!=64: reasons.append("sealed_recipe_fingerprint_required")
        if len(str(record.get("snapshot_fingerprint") or ""))!=64: reasons.append("snapshot_fingerprint_required")
        if len(str(record.get("plan_fingerprint") or ""))!=64: reasons.append("plan_fingerprint_required")
        reasons=tuple(dict.fromkeys(reasons))
        return LearnedPreflightProvenanceVerification(not reasons,reasons)
