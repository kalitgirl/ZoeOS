from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
from typing import Any, Mapping

from .evolution_journal import EvolutionJournal
from .stable_step_orchestrator import StableStepOrchestrator
from .stable_validation_coordinator import (
    EVIDENCE_SCHEMA as VALIDATION_EVIDENCE_SCHEMA,
    StableStepValidationCoordinator,
)


ATTESTATION_SCHEMA = "zoeos.evolution-stable-external-attestation.v1"
OUTCOME_SCHEMA = "zoeos.evolution-stable-outcome-record.v1"
COMPONENT_VERSION = "0.1.0"
_SHA40 = re.compile(r"^[0-9a-f]{40}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_REMOTE_GATE_PREFIX = "exact-packaged-candidate GitHub runtime validation"
_REMOTE_CHECKS = ("runtime_validation", "source_snapshot", "surfacecorrect_integration")
_MAX_EVIDENCE_REF = 256


class StableOutcomeRecorderError(ValueError):
    """Raised when validation evidence cannot safely become Evolution learning."""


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
        raise StableOutcomeRecorderError(reason)


def _verified_fingerprint(payload: Mapping[str, Any], field: str, reason: str) -> str:
    _require(isinstance(payload, Mapping), reason)
    unsigned = deepcopy(dict(payload))
    claimed = unsigned.pop(field, None)
    _require(isinstance(claimed, str) and _SHA256.fullmatch(claimed) is not None, reason)
    _require(claimed == _fingerprint(unsigned), reason)
    return claimed


def _gate_result_map(attestations: Mapping[str, Any], expected: list[str]) -> dict[str, dict[str, Any]]:
    results = attestations.get("gate_results")
    _require(isinstance(results, list), "stable_outcome_gate_results_invalid")
    _require(len(results) == len(expected), "stable_outcome_gate_count_mismatch")
    mapped: dict[str, dict[str, Any]] = {}
    for item in results:
        _require(isinstance(item, Mapping), "stable_outcome_gate_result_invalid")
        declaration = item.get("declaration")
        _require(isinstance(declaration, str) and declaration in expected,
                 "stable_outcome_gate_declaration_invalid")
        _require(declaration not in mapped, "stable_outcome_gate_duplicate")
        _require(item.get("status") in {"success", "failure"}, "stable_outcome_gate_status_invalid")
        ref = item.get("evidence_ref")
        _require(isinstance(ref, str) and 0 < len(ref) <= _MAX_EVIDENCE_REF,
                 "stable_outcome_gate_evidence_ref_invalid")
        mapped[declaration] = dict(item)
    _require(set(mapped) == set(expected), "stable_outcome_gate_coverage_mismatch")
    return mapped


class StableOutcomeRecorder:
    """Write one bounded Evolution outcome only after all validation evidence is bound.

    The recorder verifies a current stable-step handoff, the exact validation request
    implied by that handoff, the fingerprinted bounded-validation evidence, and a
    fingerprinted set of host-supplied external gate attestations. It then derives
    success/failure rather than trusting a caller-supplied outcome and appends only
    the bounded result to EvolutionJournal.

    This is an integrity and orchestration boundary, not an identity authenticator.
    The host remains responsible for authenticating owner/session and external CI
    evidence before providing attestation packets.
    """

    def __init__(
        self,
        project_root: str | Path,
        journal: EvolutionJournal,
        *,
        orchestrator: StableStepOrchestrator | None = None,
        validation_coordinator: StableStepValidationCoordinator | None = None,
    ) -> None:
        self.project_root = Path(project_root).resolve()
        self.journal = journal
        self.orchestrator = orchestrator or StableStepOrchestrator(
            self.project_root, journal=journal
        )
        self.validation_coordinator = (
            validation_coordinator
            or StableStepValidationCoordinator(
                self.project_root, orchestrator=self.orchestrator
            )
        )

    def _verify_validation_evidence(
        self,
        handoff: Mapping[str, Any],
        evidence: Mapping[str, Any],
    ) -> tuple[dict[str, Any], dict[str, Any], str]:
        verification = self.orchestrator.verify_current(handoff)
        _require(getattr(verification, "ok", False), "stable_outcome_handoff_not_current")
        _require(isinstance(evidence, Mapping), "stable_outcome_validation_evidence_invalid")
        _require(evidence.get("schema") == VALIDATION_EVIDENCE_SCHEMA,
                 "stable_outcome_validation_evidence_schema")
        evidence_fp = _verified_fingerprint(
            evidence,
            "evidence_fingerprint_sha256",
            "stable_outcome_validation_evidence_fingerprint",
        )

        source_revision = evidence.get("source_revision")
        candidate_digest = evidence.get("candidate_artifact_sha256")
        _require(isinstance(source_revision, str) and _SHA40.fullmatch(source_revision) is not None,
                 "stable_outcome_source_revision_invalid")
        _require(isinstance(candidate_digest, str) and _SHA256.fullmatch(candidate_digest) is not None,
                 "stable_outcome_candidate_digest_invalid")

        request = self.validation_coordinator.prepare_request(
            handoff,
            source_revision=source_revision,
            candidate_artifact_sha256=candidate_digest,
        )
        _require(
            evidence.get("request_fingerprint_sha256")
            == request.get("request_fingerprint_sha256"),
            "stable_outcome_request_fingerprint_mismatch",
        )
        for field in (
            "handoff_fingerprint_sha256",
            "control_state_fingerprint_sha256",
            "source_revision",
            "candidate_artifact_sha256",
        ):
            _require(evidence.get(field) == request.get(field),
                     "stable_outcome_validation_binding_mismatch:" + field)

        owner_session = evidence.get("owner_session")
        _require(isinstance(owner_session, Mapping), "stable_outcome_owner_session_missing")
        _require(owner_session.get("exact_request_fingerprint_confirmed") is True,
                 "stable_outcome_owner_confirmation_missing")
        _require(owner_session.get("identity_authenticated_by_host") is True,
                 "stable_outcome_owner_authentication_missing")

        bounded = evidence.get("bounded_validation")
        _require(isinstance(bounded, Mapping) and bounded.get("passed") is True,
                 "stable_outcome_bounded_validation_not_passed")
        _require(bounded.get("test_paths") == request.get("bounded_test_paths"),
                 "stable_outcome_bounded_test_binding_mismatch")
        receipt_verification = bounded.get("receipt_verification")
        _require(
            isinstance(receipt_verification, Mapping)
            and receipt_verification.get("ok") is True,
            "stable_outcome_receipt_not_verified",
        )
        receipt_fp = bounded.get("receipt_fingerprint_sha256")
        _require(isinstance(receipt_fp, str) and _SHA256.fullmatch(receipt_fp) is not None,
                 "stable_outcome_receipt_fingerprint_invalid")

        expected_external = request.get("external_gates")
        _require(isinstance(expected_external, list),
                 "stable_outcome_external_gate_plan_invalid")
        _require(evidence.get("pending_external_gates") == expected_external,
                 "stable_outcome_external_gate_plan_mismatch")
        _require(evidence.get("full_validation_complete") is (not expected_external),
                 "stable_outcome_validation_completion_flag_invalid")
        hook = evidence.get("learning_hook")
        _require(isinstance(hook, Mapping) and hook.get("journal_write_performed") is False,
                 "stable_outcome_validation_learning_hook_invalid")
        return dict(request), dict(evidence), evidence_fp

    def _verify_attestations(
        self,
        request: Mapping[str, Any],
        evidence_fp: str,
        attestations: Mapping[str, Any],
    ) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]], str]:
        _require(isinstance(attestations, Mapping), "stable_outcome_attestations_invalid")
        _require(attestations.get("schema") == ATTESTATION_SCHEMA,
                 "stable_outcome_attestation_schema")
        attestation_fp = _verified_fingerprint(
            attestations,
            "attestation_fingerprint_sha256",
            "stable_outcome_attestation_fingerprint",
        )
        for field in (
            "request_fingerprint_sha256",
            "handoff_fingerprint_sha256",
            "source_revision",
            "candidate_artifact_sha256",
        ):
            expected_field = request.get(field)
            _require(attestations.get(field) == expected_field,
                     "stable_outcome_attestation_binding_mismatch:" + field)
        _require(
            attestations.get("validation_evidence_fingerprint_sha256") == evidence_fp,
            "stable_outcome_attestation_evidence_mismatch",
        )

        expected_external = list(request.get("external_gates") or [])
        mapped = _gate_result_map(attestations, expected_external)

        remote_decl = next(
            (item for item in expected_external if item.startswith(_REMOTE_GATE_PREFIX)),
            None,
        )
        remote_runs = attestations.get("remote_runs")
        if remote_decl is None:
            _require(remote_runs in ({}, None), "stable_outcome_unexpected_remote_runs")
            normalized_runs: dict[str, dict[str, Any]] = {}
        else:
            _require(isinstance(remote_runs, Mapping), "stable_outcome_remote_runs_invalid")
            _require(set(remote_runs) == set(_REMOTE_CHECKS),
                     "stable_outcome_remote_run_coverage_mismatch")
            normalized_runs = {}
            for name in _REMOTE_CHECKS:
                run = remote_runs.get(name)
                _require(isinstance(run, Mapping), "stable_outcome_remote_run_invalid:" + name)
                _require(run.get("status") in {"success", "failure"},
                         "stable_outcome_remote_run_status_invalid:" + name)
                run_id = run.get("run_id")
                _require(type(run_id) is int and run_id > 0,
                         "stable_outcome_remote_run_id_invalid:" + name)
                _require(run.get("source_revision") == request.get("source_revision"),
                         "stable_outcome_remote_revision_mismatch:" + name)
                _require(run.get("candidate_artifact_sha256")
                         == request.get("candidate_artifact_sha256"),
                         "stable_outcome_remote_candidate_mismatch:" + name)
                normalized_runs[name] = dict(run)

            remote_gate_status = mapped[remote_decl]["status"]
            remote_all_success = all(
                run["status"] == "success" for run in normalized_runs.values()
            )
            _require(
                (remote_gate_status == "success") == remote_all_success,
                "stable_outcome_remote_gate_status_mismatch",
            )

        return mapped, normalized_runs, attestation_fp

    def record(
        self,
        handoff: Mapping[str, Any],
        validation_evidence: Mapping[str, Any],
        external_attestations: Mapping[str, Any],
        *,
        rollback_performed: bool,
    ) -> dict[str, Any]:
        _require(type(rollback_performed) is bool,
                 "stable_outcome_rollback_performed_must_be_boolean")
        request, evidence, evidence_fp = self._verify_validation_evidence(
            handoff, validation_evidence
        )
        gate_results, remote_runs, attestation_fp = self._verify_attestations(
            request, evidence_fp, external_attestations
        )

        gate_failures = sorted(
            declaration
            for declaration, item in gate_results.items()
            if item["status"] == "failure"
        )
        remote_failures = sorted(
            name for name, run in remote_runs.items() if run["status"] == "failure"
        )
        success = not gate_failures and not remote_failures
        outcome = "success" if success else "failure"

        stable = handoff.get("stable")
        next_step = handoff.get("next_step")
        _require(isinstance(stable, Mapping) and isinstance(next_step, Mapping),
                 "stable_outcome_handoff_shape_invalid")
        stable_version = stable.get("version")
        instruction = next_step.get("instruction")
        _require(isinstance(stable_version, str) and stable_version,
                 "stable_outcome_stable_version_invalid")
        _require(isinstance(instruction, str) and instruction,
                 "stable_outcome_next_instruction_invalid")
        identity_seed = _fingerprint({
            "stable_version": stable_version,
            "next_instruction": instruction,
        })
        candidate_id = f"stable-step:{stable_version}:{identity_seed[:16]}"
        proposal_fingerprint = _fingerprint({
            "candidate_id": candidate_id,
            "handoff_fingerprint_sha256": request["handoff_fingerprint_sha256"],
            "source_revision": request["source_revision"],
            "candidate_artifact_sha256": request["candidate_artifact_sha256"],
            "request_fingerprint_sha256": request["request_fingerprint_sha256"],
        })

        status_before = self.journal.status()
        verification_before = status_before.get("verification")
        _require(
            isinstance(verification_before, Mapping)
            and verification_before.get("ok") is True,
            "stable_outcome_journal_not_verified",
        )
        confidence_map = status_before.get("candidate_confidence")
        _require(isinstance(confidence_map, Mapping),
                 "stable_outcome_journal_confidence_invalid")
        starting_confidence = confidence_map.get(candidate_id, 0.5)

        failed_material = {
            "gate_failures": gate_failures,
            "remote_failures": remote_failures,
        }
        journal_evidence = {
            "source": "stable_validation_v1",
            "stable_version": stable_version,
            "source_revision": request["source_revision"],
            "candidate_artifact_sha256": request["candidate_artifact_sha256"],
            "handoff_fingerprint": request["handoff_fingerprint_sha256"],
            "validation_evidence_fingerprint": evidence_fp,
            "external_attestation_fingerprint": attestation_fp,
            "failed_gate_count": len(gate_failures) + len(remote_failures),
            "failed_gate_fingerprint": _fingerprint(failed_material),
        }
        append_result = self.journal.append_with_status(
            candidate_id=candidate_id,
            proposal_fingerprint=proposal_fingerprint,
            outcome=outcome,
            validation_passed=success,
            rollback_performed=rollback_performed,
            starting_confidence=starting_confidence,
            evidence=journal_evidence,
        )
        record = append_result.get("record")
        _require(isinstance(record, Mapping), "stable_outcome_journal_record_invalid")
        status_after = self.journal.status()
        verification_after = status_after.get("verification")
        _require(
            isinstance(verification_after, Mapping)
            and verification_after.get("ok") is True,
            "stable_outcome_journal_postwrite_not_verified",
        )

        packet: dict[str, Any] = {
            "schema": OUTCOME_SCHEMA,
            "component_version": COMPONENT_VERSION,
            "state": "recorded" if append_result.get("appended") else "already_recorded",
            "candidate_id": candidate_id,
            "proposal_fingerprint_sha256": proposal_fingerprint,
            "outcome": outcome,
            "validation_passed": success,
            "rollback_performed": rollback_performed,
            "source_revision": request["source_revision"],
            "candidate_artifact_sha256": request["candidate_artifact_sha256"],
            "handoff_fingerprint_sha256": request["handoff_fingerprint_sha256"],
            "validation_evidence_fingerprint_sha256": evidence_fp,
            "external_attestation_fingerprint_sha256": attestation_fp,
            "journal_record_fingerprint_sha256": record.get("record_fingerprint"),
            "journal_fingerprint_sha256": status_after.get("journal_fingerprint"),
            "learning": {
                "journal_write_performed": bool(append_result.get("appended")),
                "idempotent_replay": not bool(append_result.get("appended")),
                "confidence_before": record.get("confidence_before"),
                "confidence_after": record.get("confidence_after"),
            },
            "authority": {
                "bounded_verified_learning_write": True,
                "may_edit_source": False,
                "may_execute_commands": False,
                "may_approve": False,
                "may_self_approve": False,
                "may_commit": False,
                "may_push": False,
                "may_merge": False,
                "may_deploy": False,
                "may_promote": False,
            },
        }
        packet["outcome_fingerprint_sha256"] = _fingerprint(packet)
        return packet
