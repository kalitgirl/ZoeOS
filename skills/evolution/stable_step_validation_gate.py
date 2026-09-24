from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict, dataclass
import re
import shlex
from typing import Any

from .safe_evolution_proposal_engine import fingerprint
from .stable_step_orchestrator import StableStepOrchestrator


SCHEMA = "zoeos.evolution-stable-step-validation-plan.v1"
SHELL_META_RE = re.compile(r"[;&|><`$\r\n]")
SAFE_TOKEN_RE = re.compile(r"^[A-Za-z0-9_./*?:=+-]+$")
SMOKE_TEST_RE = re.compile(r"^tests/smoke_test_[A-Za-z0-9_]+\.py$")
EXTERNAL_SMOKE_SWEEP = "all tests/smoke_test_v*.py with repository root on PYTHONPATH"
EXTERNAL_PACKAGED_GATE = "exact-packaged-candidate GitHub runtime validation, source snapshot and integration checks before merge"
MAX_STEPS = 64


class StableStepValidationGateError(ValueError):
    pass


@dataclass(frozen=True)
class StableStepValidationPlanVerification:
    ok: bool
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _require(condition: bool, reason: str) -> None:
    if not condition:
        raise StableStepValidationGateError(reason)


def _safe_tokens(tokens: list[str]) -> bool:
    return all(isinstance(token, str) and token and SAFE_TOKEN_RE.fullmatch(token) for token in tokens)


class StableStepValidationGate:
    """Convert a current stable-step handoff into a bounded validation plan.

    This component is deliberately planning-only. It does not execute commands.
    It accepts only a narrow, explicit set of Python test command shapes plus two
    known external evidence gates. Shell syntax, inline Python, unknown runners,
    and altered handoffs fail closed before any trusted executor can be involved.
    """

    def __init__(self, orchestrator: StableStepOrchestrator):
        if not isinstance(orchestrator, StableStepOrchestrator):
            raise StableStepValidationGateError("stable_step_validation_orchestrator_invalid")
        self.orchestrator = orchestrator

    @staticmethod
    def classify_requirement(requirement: Any) -> dict[str, Any]:
        _require(isinstance(requirement, str) and requirement.strip(),
                 "stable_step_validation_requirement_invalid")
        requirement = requirement.strip()
        _require(len(requirement) <= 4096, "stable_step_validation_requirement_too_long")
        _require(SHELL_META_RE.search(requirement) is None,
                 "stable_step_validation_shell_syntax_rejected")

        if requirement == EXTERNAL_SMOKE_SWEEP:
            return {
                "executor_kind": "external_smoke_sweep",
                "argv": None,
                "evidence_required": True,
                "execution_allowed_here": False,
            }
        if requirement == EXTERNAL_PACKAGED_GATE:
            return {
                "executor_kind": "external_github_gate",
                "argv": None,
                "evidence_required": True,
                "execution_allowed_here": False,
            }

        try:
            tokens = shlex.split(requirement, posix=True)
        except ValueError as exc:
            raise StableStepValidationGateError("stable_step_validation_command_parse_failed") from exc
        _require(tokens and tokens[0] == "python", "stable_step_validation_runner_untrusted")
        _require(_safe_tokens(tokens), "stable_step_validation_token_invalid")

        if len(tokens) == 2 and SMOKE_TEST_RE.fullmatch(tokens[1]):
            return {
                "executor_kind": "trusted_python_smoke_test",
                "argv": tokens,
                "evidence_required": True,
                "execution_allowed_here": False,
            }

        if len(tokens) >= 4 and tokens[1:3] == ["-m", "unittest"]:
            args = tokens[3:]
            allowed_options = {"-v", "-q", "-s", "-p", "-t", "-k", "--failfast", "--buffer", "--locals"}
            for token in args:
                if token.startswith("-"):
                    _require(token in allowed_options, "stable_step_validation_unittest_option_untrusted")
            _require("-c" not in tokens, "stable_step_validation_inline_python_rejected")
            return {
                "executor_kind": "trusted_python_unittest",
                "argv": tokens,
                "evidence_required": True,
                "execution_allowed_here": False,
            }

        raise StableStepValidationGateError("stable_step_validation_command_untrusted")

    def prepare_validation_plan(self) -> dict[str, Any]:
        handoff = self.orchestrator.prepare_next_step()
        verification = self.orchestrator.verify_current(handoff)
        _require(verification.ok, "stable_step_validation_handoff_not_current")

        requirements = handoff.get("next_step", {}).get("required_validation")
        _require(isinstance(requirements, list) and requirements,
                 "stable_step_validation_requirements_missing")
        _require(len(requirements) <= MAX_STEPS, "stable_step_validation_step_limit")

        steps: list[dict[str, Any]] = []
        for index, requirement in enumerate(requirements, start=1):
            classification = self.classify_requirement(requirement)
            steps.append({
                "index": index,
                "requirement": requirement,
                "requirement_fingerprint": fingerprint({"requirement": requirement}),
                **classification,
                "status": "pending",
                "executed": False,
            })

        plan: dict[str, Any] = {
            "schema": SCHEMA,
            "state": "planned_not_executed",
            "handoff_fingerprint": handoff["handoff_fingerprint"],
            "stable": {
                "version": handoff["stable"]["version"],
                "artifact": handoff["stable"]["artifact"],
                "artifact_sha256": handoff["stable"]["artifact_sha256"],
                "control_state_fingerprint": handoff["stable"]["control_state"]["state_fingerprint"],
            },
            "steps": steps,
            "rules": [
                "Only execute steps through a separate trusted executor after this plan verifies current.",
                "Never execute artifact strings through a shell.",
                "Use argv-style execution for allowed Python tests and collect evidence for every step.",
                "Treat smoke sweeps and packaged-candidate GitHub checks as external evidence gates.",
                "Do not mark any step executed or successful without an evidence receipt bound to this plan.",
                "Fail closed if the stable handoff, control-state fingerprint, requirement list, or plan fingerprint changes.",
            ],
            "authority": {
                "may_execute_commands": False,
                "may_edit_source": False,
                "may_write_learning": False,
                "may_approve": False,
                "may_commit": False,
                "may_push": False,
                "may_merge": False,
                "may_deploy": False,
                "may_promote": False,
            },
        }
        plan["plan_fingerprint"] = fingerprint(plan)
        return plan

    def verify_current(self, plan: Any) -> StableStepValidationPlanVerification:
        if not isinstance(plan, dict):
            return StableStepValidationPlanVerification(False, ("stable_step_validation_plan_must_be_object",))

        reasons: list[str] = []
        supplied = plan.get("plan_fingerprint")
        unsigned = deepcopy(plan)
        unsigned.pop("plan_fingerprint", None)
        try:
            recomputed = fingerprint(unsigned)
        except (TypeError, ValueError, RecursionError):
            recomputed = None
        if not isinstance(supplied, str) or supplied != recomputed:
            reasons.append("stable_step_validation_plan_fingerprint_mismatch")

        try:
            expected = self.prepare_validation_plan()
        except (StableStepValidationGateError, ValueError, TypeError, OSError, RecursionError) as exc:
            reasons.append(str(exc) or exc.__class__.__name__)
            return StableStepValidationPlanVerification(False, tuple(dict.fromkeys(reasons)))

        if plan != expected:
            reasons.insert(0, "stable_step_validation_plan_not_current")
            if supplied == recomputed and supplied != expected.get("plan_fingerprint"):
                reasons.append("stable_step_validation_plan_fingerprint_stale")

        return StableStepValidationPlanVerification(not reasons, tuple(dict.fromkeys(reasons)))
