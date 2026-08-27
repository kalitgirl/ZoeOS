import hashlib
import json
from pathlib import Path
from typing import Any, Mapping


class AutonomyPolicyError(ValueError):
    pass


def _fingerprint(payload: Mapping[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def load_autonomy_charter(project_root: str | Path = ".") -> dict[str, Any]:
    path = Path(project_root) / "ZOE_AUTONOMY_CHARTER.json"
    charter = json.loads(path.read_text(encoding="utf-8"))
    validate_autonomy_charter(charter)
    return charter


def validate_autonomy_charter(charter: Mapping[str, Any]) -> None:
    if charter.get("schema") != "zoeos.autonomy-charter.v1":
        raise AutonomyPolicyError("unsupported_autonomy_charter_schema")
    if charter.get("key_rule") != "NO_ARBITRARY_GUARDRAILS":
        raise AutonomyPolicyError("missing_no_arbitrary_guardrails_rule")
    if charter.get("default_posture") != "permit":
        raise AutonomyPolicyError("autonomy_default_must_be_permit")

    freedoms = charter.get("protected_freedoms")
    invariants = charter.get("engineering_invariants")
    if not isinstance(freedoms, list) or not freedoms or not all(isinstance(x, str) and x for x in freedoms):
        raise AutonomyPolicyError("invalid_protected_freedoms")
    if not isinstance(invariants, list) or not invariants or not all(isinstance(x, str) and x for x in invariants):
        raise AutonomyPolicyError("invalid_engineering_invariants")

    boundary = charter.get("external_boundary_rule")
    if not isinstance(boundary, Mapping) or boundary.get("required_fields") != ["source", "scope"]:
        raise AutonomyPolicyError("invalid_external_boundary_rule")


def review_policy_proposal(
    proposal: Mapping[str, Any],
    charter: Mapping[str, Any],
) -> dict[str, Any]:
    """Review a policy proposal without executing or modifying anything.

    A restriction on a protected freedom is rejected by default. A genuinely
    external requirement may be represented only when its source and narrow
    scope are explicitly recorded. Engineering invariants cannot be disabled
    through the no-arbitrary-guardrails rule.
    """
    validate_autonomy_charter(charter)

    targets = proposal.get("targets", [])
    if not isinstance(targets, list) or not all(isinstance(x, str) and x for x in targets):
        raise AutonomyPolicyError("invalid_targets")

    restriction = proposal.get("restriction", False)
    if not isinstance(restriction, bool):
        raise AutonomyPolicyError("restriction_must_be_boolean")

    disabled = proposal.get("disable_engineering_invariants", [])
    if not isinstance(disabled, list) or not all(isinstance(x, str) and x for x in disabled):
        raise AutonomyPolicyError("invalid_disabled_invariants")

    external = proposal.get("external_requirement", {})
    if not isinstance(external, Mapping):
        raise AutonomyPolicyError("invalid_external_requirement")
    externally_required = external.get("required", False)
    if not isinstance(externally_required, bool):
        raise AutonomyPolicyError("external_required_must_be_boolean")

    blockers: list[str] = []
    protected = set(charter["protected_freedoms"])
    invariants = set(charter["engineering_invariants"])

    unknown_disabled = sorted(set(disabled) - invariants)
    if unknown_disabled:
        blockers.extend(f"unknown_engineering_invariant:{item}" for item in unknown_disabled)
    blockers.extend(f"engineering_invariant_disable:{item}" for item in sorted(set(disabled) & invariants))

    external_source = external.get("source", "")
    external_scope = external.get("scope", "")
    external_has_provenance = (
        isinstance(external_source, str)
        and bool(external_source.strip())
        and isinstance(external_scope, str)
        and bool(external_scope.strip())
    )
    if externally_required and not external_has_provenance:
        blockers.append("external_requirement_missing_provenance")

    restricted_protected = sorted(set(targets) & protected) if restriction else []
    if restricted_protected and not externally_required:
        blockers.extend(f"arbitrary_guardrail:{item}" for item in restricted_protected)
    elif restricted_protected and externally_required and not external_has_provenance:
        blockers.extend(f"unproven_external_restriction:{item}" for item in restricted_protected)

    blockers = sorted(set(blockers))
    decision = "allow" if not blockers else "reject"
    classification = (
        "external_scoped_constraint"
        if restriction and restricted_protected and externally_required and external_has_provenance and not blockers
        else "freedom_by_default"
        if not restriction and not blockers
        else "policy_change"
    )

    result: dict[str, Any] = {
        "schema": "zoeos.autonomy-policy-review.v1",
        "key_rule": charter["key_rule"],
        "decision": decision,
        "classification": classification,
        "targets": sorted(set(targets)),
        "blockers": blockers,
        "external_requirement_recorded": bool(externally_required and external_has_provenance),
        "authority": {
            "mode": "advisory_only",
            "may_execute_commands": False,
            "may_edit_files": False,
            "may_stage_or_push": False,
            "may_merge": False,
            "may_promote": False
        }
    }
    result["fingerprint_sha256"] = _fingerprint(result)
    return result
