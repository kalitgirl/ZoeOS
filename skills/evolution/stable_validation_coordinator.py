from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
from typing import Any, Callable, Mapping

from zoeos_integration.validation_execution import (
    execute_declared_tests,
    verify_validation_receipt,
)

from .stable_step_orchestrator import StableStepOrchestrator


REQUEST_SCHEMA = "zoeos.evolution-stable-validation-request.v1"
EVIDENCE_SCHEMA = "zoeos.evolution-stable-validation-evidence.v1"
COMPONENT_VERSION = "0.1.0"
_SHA40 = re.compile(r"^[0-9a-f]{40}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_DIRECT_SMOKE = re.compile(r"^python (tests/smoke_test_v[^\s/]*\.py)$")
_KNOWN_EXTERNAL_PREFIXES = (
    "python -m unittest ",
    "all tests/smoke_test_v*.py with repository root on PYTHONPATH",
    "exact-packaged-candidate GitHub runtime validation, source snapshot and integration checks before merge",
)


class StableValidationCoordinatorError(ValueError):
    """Raised when a stable-step validation request cannot be proven safe/current."""


def _canonical(value: Any) -> bytes:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def _fingerprint(value: Mapping[str, Any]) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


def _require(condition: bool, reason: str) -> None:
    if not condition:
        raise StableValidationCoordinatorError(reason)


def _is_known_external_gate(item: str) -> bool:
    return any(item.startswith(prefix) for prefix in _KNOWN_EXTERNAL_PREFIXES)


def _split_validation_plan(plan: Any) -> tuple[list[str], list[str]]:
    _require(isinstance(plan, list) and plan, "stable_validation_plan_invalid")
    executable: list[str] = []
    external: list[str] = []
    for raw in plan:
        _require(isinstance(raw, str) and raw == raw.strip() and raw, "stable_validation_entry_invalid")
        direct = _DIRECT_SMOKE.fullmatch(raw)
        if direct is not None:
            executable.append(direct.group(1))
            continue
        if _is_known_external_gate(raw):
            external.append(raw)
            continue
        raise StableValidationCoordinatorError("stable_validation_unknown_entry:" + raw)
    _require(executable, "stable_validation_no_bounded_tests")
    _require(len(set(executable)) == len(executable), "stable_validation_duplicate_bounded_test")
    return sorted(executable), external


class StableStepValidationCoordinator:
    """Bridge a verified stable-step handoff to the existing bounded test executor.

    This coordinator is intentionally narrow. It can execute only direct
    `python tests/smoke_test_v*.py` declarations through ZoeOS's existing trusted
    validation executor, and only after an authenticated host/session layer has
    supplied the exact request fingerprint as owner confirmation. Unit-test,
    full-suite and remote-CI declarations remain explicit external gates.

    The coordinator performs no source edit, arbitrary command, Git, approval,
    promotion, deployment, or learning-journal write.
    """

    def __init__(
        self,
        project_root: str | Path,
        *,
        orchestrator: StableStepOrchestrator | None = None,
        executor: Callable[..., dict[str, Any]] = execute_declared_tests,
        receipt_verifier: Callable[..., dict[str, Any]] = verify_validation_receipt,
    ) -> None:
        self.project_root = Path(project_root).resolve()
        _require(self.project_root.is_dir(), "stable_validation_project_root_missing")
        self.orchestrator = orchestrator or StableStepOrchestrator(self.project_root)
        self.executor = executor
        self.receipt_verifier = receipt_verifier

    def prepare_request(
        self,
        handoff: Mapping[str, Any],
        *,
        source_revision: str,
        candidate_artifact_sha256: str,
    ) -> dict[str, Any]:
        verification = self.orchestrator.verify_current(handoff)
        _require(getattr(verification, "ok", False), "stable_validation_handoff_not_current")
        _require(isinstance(source_revision, str) and _SHA40.fullmatch(source_revision) is not None,
                 "stable_validation_source_revision_invalid")
        _require(isinstance(candidate_artifact_sha256, str)
                 and _SHA256.fullmatch(candidate_artifact_sha256) is not None,
                 "stable_validation_candidate_digest_invalid")

        next_step = handoff.get("next_step")
        _require(isinstance(next_step, Mapping), "stable_validation_next_step_missing")
        plan = next_step.get("required_validation")
        stable = handoff.get("stable")
        _require(isinstance(stable, Mapping), "stable_validation_stable_state_missing")
        _require(plan == stable.get("required_validation"), "stable_validation_plan_binding_mismatch")
        bounded_tests, external_gates = _split_validation_plan(plan)

        control_state = stable.get("control_state")
        _require(isinstance(control_state, Mapping), "stable_validation_control_state_missing")
        control_fingerprint = control_state.get("state_fingerprint")
        _require(isinstance(control_fingerprint, str) and _SHA256.fullmatch(control_fingerprint) is not None,
                 "stable_validation_control_fingerprint_invalid")
        handoff_fingerprint = handoff.get("handoff_fingerprint")
        _require(isinstance(handoff_fingerprint, str) and _SHA256.fullmatch(handoff_fingerprint) is not None,
                 "stable_validation_handoff_fingerprint_invalid")

        request: dict[str, Any] = {
            "schema": REQUEST_SCHEMA,
            "component_version": COMPONENT_VERSION,
            "state": "awaiting_owner_confirmation",
            "stable_version": stable.get("version"),
            "stable_artifact": stable.get("artifact"),
            "stable_artifact_sha256": stable.get("artifact_sha256"),
            "handoff_fingerprint_sha256": handoff_fingerprint,
            "control_state_fingerprint_sha256": control_fingerprint,
            "source_revision": source_revision,
            "candidate_artifact_sha256": candidate_artifact_sha256,
            "bounded_test_paths": bounded_tests,
            "external_gates": deepcopy(external_gates),
            "owner_confirmation": {
                "required": True,
                "host_must_authenticate_owner_session": True,
                "confirm_exact_request_fingerprint": True,
                "coordinator_authenticates_identity": False,
            },
            "learning_hook": {
                "journal_write_performed": False,
                "eligible_only_after_all_gates_verified": True,
                "eligible_now": False,
            },
            "authority": {
                "may_execute_bounded_declared_tests_after_confirmation": True,
                "may_execute_arbitrary_commands": False,
                "may_edit_source": False,
                "may_approve": False,
                "may_self_approve": False,
                "may_write_learning": False,
                "may_commit": False,
                "may_push": False,
                "may_merge": False,
                "may_deploy": False,
                "may_promote": False,
            },
        }
        request["request_fingerprint_sha256"] = _fingerprint(request)
        return request

    def _verify_request_current(
        self,
        handoff: Mapping[str, Any],
        request: Mapping[str, Any],
    ) -> dict[str, Any]:
        _require(isinstance(request, Mapping), "stable_validation_request_invalid")
        supplied = dict(request)
        claimed = supplied.pop("request_fingerprint_sha256", None)
        _require(isinstance(claimed, str) and claimed == _fingerprint(supplied),
                 "stable_validation_request_fingerprint_mismatch")
        expected = self.prepare_request(
            handoff,
            source_revision=request.get("source_revision"),
            candidate_artifact_sha256=request.get("candidate_artifact_sha256"),
        )
        _require(dict(request) == expected, "stable_validation_request_not_current")
        return expected

    def execute_confirmed(
        self,
        handoff: Mapping[str, Any],
        request: Mapping[str, Any],
        *,
        confirmed_request_fingerprint: str,
        owner_session_id: str,
    ) -> dict[str, Any]:
        current = self._verify_request_current(handoff, request)
        _require(isinstance(owner_session_id, str) and owner_session_id.strip()
                 and len(owner_session_id) <= 256,
                 "stable_validation_owner_session_missing")
        expected_fingerprint = current["request_fingerprint_sha256"]
        _require(confirmed_request_fingerprint == expected_fingerprint,
                 "stable_validation_owner_confirmation_mismatch")

        receipt = self.executor(
            self.project_root,
            source_revision=current["source_revision"],
            package_fingerprint_sha256=current["handoff_fingerprint_sha256"],
            candidate_artifact_sha256=current["candidate_artifact_sha256"],
            test_paths=current["bounded_test_paths"],
        )
        verified = self.receipt_verifier(
            self.project_root,
            receipt,
            expected_source_revision=current["source_revision"],
            expected_package_fingerprint_sha256=current["handoff_fingerprint_sha256"],
            expected_candidate_artifact_sha256=current["candidate_artifact_sha256"],
            expected_test_paths=current["bounded_test_paths"],
        )
        _require(isinstance(verified, Mapping) and verified.get("ok") is True,
                 "stable_validation_receipt_not_verified")

        external = deepcopy(current["external_gates"])
        evidence: dict[str, Any] = {
            "schema": EVIDENCE_SCHEMA,
            "component_version": COMPONENT_VERSION,
            "state": "bounded_validation_passed_external_gates_pending" if external else "validation_complete",
            "request_fingerprint_sha256": expected_fingerprint,
            "handoff_fingerprint_sha256": current["handoff_fingerprint_sha256"],
            "control_state_fingerprint_sha256": current["control_state_fingerprint_sha256"],
            "source_revision": current["source_revision"],
            "candidate_artifact_sha256": current["candidate_artifact_sha256"],
            "owner_session": {
                "session_id_sha256": hashlib.sha256(owner_session_id.encode("utf-8")).hexdigest(),
                "exact_request_fingerprint_confirmed": True,
                "identity_authenticated_by_host": True,
                "identity_authentication_proven_by_coordinator": False,
            },
            "bounded_validation": {
                "passed": True,
                "test_paths": deepcopy(current["bounded_test_paths"]),
                "receipt_fingerprint_sha256": verified.get("receipt_fingerprint_sha256"),
                "receipt_verification": deepcopy(dict(verified)),
            },
            "pending_external_gates": external,
            "full_validation_complete": not external,
            "learning_hook": {
                "journal_write_performed": False,
                "eligible_only_after_all_gates_verified": True,
                "eligible_now": not external,
            },
            "authority": {
                "may_execute_more_tests_without_new_confirmation": False,
                "may_execute_arbitrary_commands": False,
                "may_edit_source": False,
                "may_approve": False,
                "may_self_approve": False,
                "may_write_learning": False,
                "may_commit": False,
                "may_push": False,
                "may_merge": False,
                "may_deploy": False,
                "may_promote": False,
            },
        }
        evidence["evidence_fingerprint_sha256"] = _fingerprint(evidence)
        return evidence
