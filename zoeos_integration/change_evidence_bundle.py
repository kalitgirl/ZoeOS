from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
import hashlib
import json

SCHEMA_VERSION = 1


class ChangeEvidenceError(ValueError):
    pass


@dataclass(frozen=True)
class EvidenceVerification:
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


def _sha256_bytes(value):
    return hashlib.sha256(value).hexdigest()


class ChangeEvidenceBundle:
    """Build deterministic, non-executable evidence from a successful preflight."""

    def __init__(self, project_root):
        self.project_root = Path(project_root).resolve()

    @staticmethod
    def _safe_rel(value):
        path = Path(str(value))
        if path.is_absolute() or ".." in path.parts:
            raise ChangeEvidenceError("evidence_path_escape")
        return path.as_posix()

    @staticmethod
    def _plan_material(plan):
        return {
            "proposal_id": plan.get("proposal_id"),
            "title": plan.get("title"),
            "touched_files": plan.get("touched_files") or [],
            "required_tests": plan.get("required_tests") or [],
            "snapshot_fingerprint": plan.get("snapshot_fingerprint"),
        }

    @classmethod
    def plan_fingerprint(cls, plan):
        return _sha256_bytes(_canonical(cls._plan_material(dict(plan or {}))))

    def build(self, preflight_bundle, *, baseline_commit, system_version):
        bundle = dict(preflight_bundle or {})
        snapshot = dict(bundle.get("snapshot") or {})
        plan = dict(bundle.get("plan") or {})
        report = dict(bundle.get("report") or {})

        reasons = []
        if report.get("ready_to_stage") is not True:
            reasons.append("preflight_not_ready")

        snapshot_fp = str(snapshot.get("fingerprint") or "")
        report_snapshot_fp = str(report.get("snapshot_fingerprint") or "")
        if not snapshot_fp or snapshot_fp != report_snapshot_fp:
            reasons.append("snapshot_fingerprint_mismatch")

        actual_plan_fp = self.plan_fingerprint(plan)
        report_plan_fp = str(report.get("plan_fingerprint") or "")
        if not report_plan_fp or report_plan_fp != actual_plan_fp:
            reasons.append("plan_fingerprint_mismatch")

        touched = [self._safe_rel(item) for item in (plan.get("touched_files") or [])]
        tests = tuple(str(x) for x in (plan.get("required_tests") or []) if str(x))
        if not tests:
            reasons.append("required_tests_missing")

        if plan.get("commands") or plan.get("shell"):
            reasons.append("commands_forbidden")
        if not baseline_commit:
            reasons.append("baseline_commit_required")
        if not system_version:
            reasons.append("system_version_required")

        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise ChangeEvidenceError("|".join(reasons))

        evidence = {
            "schema_version": SCHEMA_VERSION,
            "system_version": str(system_version),
            "baseline_commit": str(baseline_commit),
            "proposal_id": str(plan.get("proposal_id") or ""),
            "snapshot_fingerprint": snapshot_fp,
            "plan_fingerprint": actual_plan_fp,
            "touched_files": sorted(dict.fromkeys(touched)),
            "required_tests": sorted(dict.fromkeys(tests)),
            "preflight_ready_to_stage": True,
            "execution_authority": False,
            "claims_executed": False,
            "claims_promoted": False,
        }
        evidence["evidence_fingerprint"] = _sha256_bytes(_canonical(evidence))
        return evidence

    @staticmethod
    def verify(evidence):
        evidence = dict(evidence or {})
        reasons = []
        expected = evidence.get("evidence_fingerprint")
        material = dict(evidence)
        material.pop("evidence_fingerprint", None)

        if evidence.get("schema_version") != SCHEMA_VERSION:
            reasons.append("schema_version")
        if not isinstance(expected, str) or len(expected) != 64:
            reasons.append("evidence_fingerprint_missing")
        elif _sha256_bytes(_canonical(material)) != expected:
            reasons.append("evidence_fingerprint_mismatch")
        if evidence.get("execution_authority") is not False:
            reasons.append("execution_authority_must_be_false")
        if evidence.get("claims_executed") is not False:
            reasons.append("claims_executed_must_be_false")
        if evidence.get("claims_promoted") is not False:
            reasons.append("claims_promoted_must_be_false")

        return EvidenceVerification(not reasons, tuple(reasons))

    @staticmethod
    def write(evidence, path):
        verification = ChangeEvidenceBundle.verify(evidence)
        if not verification.ok:
            raise ChangeEvidenceError("invalid_evidence:" + ",".join(verification.reasons))
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(path.suffix + ".tmp")
        temp.write_text(json.dumps(evidence, sort_keys=True, indent=2) + "\n", encoding="utf-8")
        temp.replace(path)
        return path
