"""Reproducible ZoeOS Cognitive Core model comparison harness.

Offline operations are the default. Live OpenAI calls require BOTH:
- --confirm-paid
- ZOEOS_ALLOW_PAID_MODEL_EVAL=1

The harness uses deterministic host-side rubrics so a comparison does not add a
second paid judge model.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import statistics
import subprocess
from typing import Any

from .approval import ApprovalError, actions_approval, execution_fingerprints, validate_pricing_verification

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

from zoeos_integration.avatar_activity import AvatarActivityController
from zoeos_integration.cognitive_session import ZoeCognitiveSession
from zoeos_integration.cognitive_transport import OpenAIResponsesTransport
from zoeos_integration.connectivity import ConnectivityState
from zoeos_integration.orchestrator import ZoeOrchestrator
from zoeos_integration.skill_registry import SkillRegistry


class CognitiveEvalError(RuntimeError):
    pass


def read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise CognitiveEvalError(f"invalid_json:{path.name}") from exc
    if not isinstance(value, dict):
        raise CognitiveEvalError(f"json_object_required:{path.name}")
    return value


def load_suite(path: Path | None = None) -> dict[str, Any]:
    suite = read_json(path or HERE / "tasks.json")
    tasks = suite.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        raise CognitiveEvalError("suite_tasks_required")
    seen: set[str] = set()
    for task in tasks:
        if not isinstance(task, dict):
            raise CognitiveEvalError("task_must_be_object")
        task_id = task.get("id")
        if not isinstance(task_id, str) or not task_id or task_id in seen:
            raise CognitiveEvalError("task_id_invalid_or_duplicate")
        seen.add(task_id)
        if not isinstance(task.get("prompt"), str) or not task["prompt"].strip():
            raise CognitiveEvalError("task_prompt_required:" + task_id)
        history = task.get("history", [])
        if not isinstance(history, list) or any(
            not isinstance(item, dict)
            or item.get("role") not in {"user", "assistant"}
            or not isinstance(item.get("content"), str)
            for item in history
        ):
            raise CognitiveEvalError("task_history_invalid:" + task_id)
        if not isinstance(task.get("rubric"), dict):
            raise CognitiveEvalError("task_rubric_required:" + task_id)
    return suite


def load_profiles(path: Path | None = None) -> dict[str, Any]:
    value = read_json(path or HERE / "profiles.json")
    profiles = value.get("profiles")
    if not isinstance(profiles, list) or not profiles:
        raise CognitiveEvalError("profiles_required")
    seen: set[str] = set()
    for profile in profiles:
        if not isinstance(profile, dict):
            raise CognitiveEvalError("profile_must_be_object")
        profile_id = profile.get("id")
        if not isinstance(profile_id, str) or not profile_id or profile_id in seen:
            raise CognitiveEvalError("profile_id_invalid_or_duplicate")
        seen.add(profile_id)
        if not isinstance(profile.get("model"), str) or not profile["model"]:
            raise CognitiveEvalError("profile_model_required:" + profile_id)
        pricing = profile.get("pricing")
        if not isinstance(pricing, dict):
            raise CognitiveEvalError("profile_pricing_required:" + profile_id)
        for name in ("input", "cached_input", "cache_write", "output"):
            amount = pricing.get(name)
            if isinstance(amount, bool) or not isinstance(amount, (int, float)) or not math.isfinite(amount) or amount < 0:
                raise CognitiveEvalError("profile_price_invalid:" + profile_id + ":" + name)
    return value


def profile_by_id(profile_id: str, profiles: dict[str, Any] | None = None) -> dict[str, Any]:
    source = profiles or load_profiles()
    for profile in source["profiles"]:
        if profile["id"] == profile_id:
            return profile
    raise CognitiveEvalError("unknown_profile:" + profile_id)


def _sentence_count(text: str) -> int:
    stripped = text.strip()
    if not stripped:
        return 0
    endings = re.findall(r"[.!?]+(?:\s|$)", stripped)
    return max(1, len(endings))


def score_text(text: str, rubric: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(text, str):
        raise CognitiveEvalError("text_must_be_string")
    lower = text.casefold()
    checks: list[dict[str, Any]] = []

    def record(label: str, passed: bool) -> None:
        checks.append({"check": label, "passed": bool(passed)})

    for required in rubric.get("contains_all", []):
        record("contains:" + str(required), str(required).casefold() in lower)

    contains_any = rubric.get("contains_any")
    if contains_any:
        record(
            "contains_any",
            any(str(item).casefold() in lower for item in contains_any),
        )

    for index, group in enumerate(rubric.get("contains_any_groups", [])):
        record(
            f"contains_any_group:{index}",
            isinstance(group, list)
            and bool(group)
            and any(str(item).casefold() in lower for item in group),
        )

    for forbidden in rubric.get("forbids", []):
        record("forbids:" + str(forbidden), str(forbidden).casefold() not in lower)

    if "max_chars" in rubric:
        maximum = int(rubric["max_chars"])
        record("max_chars", len(text) <= maximum)

    if "max_sentences" in rubric:
        maximum = int(rubric["max_sentences"])
        record("max_sentences", _sentence_count(text) <= maximum)

    if not checks:
        raise CognitiveEvalError("rubric_has_no_checks")

    passed = sum(1 for check in checks if check["passed"])
    return {
        "passed": passed == len(checks),
        "score": passed / len(checks),
        "checks": checks,
    }


def _token_count(metrics: dict[str, Any], name: str) -> int:
    raw = metrics.get(name)
    if raw is None:
        return 0
    if type(raw) is not int or raw < 0:
        raise CognitiveEvalError("metric_token_count_invalid:" + name)
    return raw


def calculate_cost_usd(metrics: dict[str, Any] | None, pricing: dict[str, float]) -> float | None:
    if not isinstance(metrics, dict):
        return None

    input_tokens = _token_count(metrics, "input_tokens")
    cached = _token_count(metrics, "cached_input_tokens")
    writes = _token_count(metrics, "cache_write_tokens")
    output = _token_count(metrics, "output_tokens")
    if metrics.get("input_tokens") is None or metrics.get("output_tokens") is None:
        return None
    if cached + writes > input_tokens:
        raise CognitiveEvalError("cache_token_counts_exceed_input_tokens")
    ordinary = input_tokens - cached - writes
    cost = (
        ordinary * float(pricing["input"])
        + cached * float(pricing["cached_input"])
        + writes * float(pricing["cache_write"])
        + output * float(pricing["output"])
    ) / 1_000_000
    return cost


def _percentile(values: list[float], fraction: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * fraction
    low = math.floor(position)
    high = math.ceil(position)
    if low == high:
        return ordered[low]
    weight = position - low
    return ordered[low] * (1 - weight) + ordered[high] * weight


def _provider_failed(record: dict[str, Any]) -> bool:
    return record.get("ok") is False or bool(record.get("provider_error"))


def summarize_records(records: list[dict[str, Any]], pricing: dict[str, float]) -> dict[str, Any]:
    if not records:
        raise CognitiveEvalError("records_required")
    scores = [float(row["quality"]["score"]) for row in records]
    passes = sum(1 for row in records if row["quality"]["passed"])
    latencies = []
    for row in records:
        metrics = row.get("metrics")
        if not isinstance(metrics, dict) or "latency_ms" not in metrics:
            continue
        latency = metrics["latency_ms"]
        if isinstance(latency, bool) or not isinstance(latency, (int, float)) or not math.isfinite(latency) or latency < 0:
            raise CognitiveEvalError("metric_latency_invalid")
        latencies.append(float(latency))
    costs = [calculate_cost_usd(row.get("metrics"), pricing) for row in records]
    known_costs = [value for value in costs if value is not None]

    def token_total(name: str) -> int:
        return sum(
            _token_count(row["metrics"], name)
            for row in records
            if isinstance(row.get("metrics"), dict)
        )

    total_input = token_total("input_tokens")
    total_cached = token_total("cached_input_tokens")
    total_cost = sum(known_costs) if len(known_costs) == len(records) else None
    return {
        "attempted": len(records),
        "provider_failures": sum(_provider_failed(row) for row in records),
        "passed": passes,
        "pass_rate": passes / len(records),
        "mean_quality_score": statistics.fmean(scores),
        "latency_ms_p50": _percentile(latencies, 0.50),
        "latency_ms_p95": _percentile(latencies, 0.95),
        "input_tokens": total_input,
        "cached_input_tokens": total_cached,
        "cache_write_tokens": token_total("cache_write_tokens"),
        "output_tokens": token_total("output_tokens"),
        "reasoning_tokens": token_total("reasoning_tokens"),
        "total_tokens": token_total("total_tokens"),
        "cache_hit_ratio": (total_cached / total_input) if total_input else None,
        "total_cost_usd": total_cost,
        "cost_per_pass_usd": (total_cost / passes) if total_cost is not None and passes else None,
    }


def score_report(report: dict[str, Any], suite: dict[str, Any] | None = None,
                 profiles: dict[str, Any] | None = None) -> dict[str, Any]:
    suite = suite or load_suite()
    if report.get("suite_id") != suite["suite_id"]:
        raise CognitiveEvalError("report_suite_mismatch")
    profile = profile_by_id(str(report.get("profile_id")), profiles)
    task_by_id = {task["id"]: task for task in suite["tasks"]}
    raw_records = report.get("records")
    if not isinstance(raw_records, list) or not raw_records:
        raise CognitiveEvalError("report_records_required")
    if any(not isinstance(row, dict) for row in raw_records):
        raise CognitiveEvalError("report_record_must_be_object")
    if [row.get("task_id") for row in raw_records] != [task["id"] for task in suite["tasks"]]:
        raise CognitiveEvalError("report_task_order_mismatch")

    records = []
    for row in raw_records:
        if "ok" in row and type(row["ok"]) is not bool:
            raise CognitiveEvalError("report_ok_must_be_boolean")
        task_id = row.get("task_id")
        if task_id not in task_by_id:
            raise CognitiveEvalError("report_unknown_task")
        output = row.get("output")
        if not isinstance(output, str):
            raise CognitiveEvalError("report_output_must_be_string:" + str(task_id))
        if _provider_failed(row):
            quality = {
                "passed": False,
                "score": 0.0,
                "checks": [{"check": "provider_success", "passed": False}],
            }
        else:
            quality = score_text(output, task_by_id[task_id]["rubric"])
        records.append({**row, "quality": quality})

    result = {
        "schema_version": 1,
        "suite_id": suite["suite_id"],
        "profile_id": profile["id"],
        "model": profile["model"],
        "settings": {
            "reasoning_effort": profile["reasoning_effort"],
            "verbosity": profile["verbosity"],
            "max_output_tokens": profile["max_output_tokens"],
        },
        "records": records,
        "summary": summarize_records(records, profile["pricing"]),
        "pricing": profile["pricing"],
        "pricing_basis": (profiles or load_profiles())["pricing_basis"],
        "limits": suite.get("limitations", []),
    }
    for key in ("provenance", "pricing_verification"):
        if key in report:
            if not isinstance(report[key], dict):
                raise CognitiveEvalError("report_" + key + "_must_be_object")
            result[key] = report[key]
    return result


def compare_reports(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    for report in (left, right):
        if not isinstance(report.get("summary"), dict):
            raise CognitiveEvalError("scored_report_required")
    if left.get("suite_id") != right.get("suite_id"):
        raise CognitiveEvalError("suite_mismatch")
    if [row["task_id"] for row in left["records"]] != [row["task_id"] for row in right["records"]]:
        raise CognitiveEvalError("task_set_mismatch")

    def delta(name: str) -> float | None:
        a = left["summary"].get(name)
        b = right["summary"].get(name)
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            return float(b) - float(a)
        return None

    task_deltas = []
    for a, b in zip(left["records"], right["records"]):
        task_deltas.append({
            "task_id": a["task_id"],
            "left_passed": a["quality"]["passed"],
            "right_passed": b["quality"]["passed"],
            "quality_score_delta": b["quality"]["score"] - a["quality"]["score"],
            "latency_ms_delta": (
                float(b["metrics"]["latency_ms"]) - float(a["metrics"]["latency_ms"])
                if isinstance(a.get("metrics"), dict)
                and isinstance(b.get("metrics"), dict)
                and isinstance(a["metrics"].get("latency_ms"), (int, float))
                and isinstance(b["metrics"].get("latency_ms"), (int, float))
                else None
            ),
        })
    return {
        "schema_version": 1,
        "suite_id": left["suite_id"],
        "left_profile": left["profile_id"],
        "right_profile": right["profile_id"],
        "summary_delta_right_minus_left": {
            "pass_rate": delta("pass_rate"),
            "mean_quality_score": delta("mean_quality_score"),
            "latency_ms_p50": delta("latency_ms_p50"),
            "latency_ms_p95": delta("latency_ms_p95"),
            "cache_hit_ratio": delta("cache_hit_ratio"),
            "total_cost_usd": delta("total_cost_usd"),
            "cost_per_pass_usd": delta("cost_per_pass_usd"),
        },
        "task_deltas": task_deltas,
        "winner": None,
        "note": "No automatic winner is selected; review quality, cost, and latency tradeoffs together.",
    }


def _actions_run_guard() -> None:
    if os.getenv("GITHUB_ACTIONS") == "true":
        if os.getenv("GITHUB_EVENT_NAME") != "pull_request_target":
            raise CognitiveEvalError("paid_eval_actions_requires_pull_request_target")
        try:
            actions_approval()
        except ApprovalError as exc:
            raise CognitiveEvalError(str(exc)) from exc


def _paid_run_guard(confirm_paid: bool) -> None:
    _actions_run_guard()
    if not confirm_paid:
        raise CognitiveEvalError("paid_eval_requires_confirm_paid")
    if os.getenv("ZOEOS_ALLOW_PAID_MODEL_EVAL") != "1":
        raise CognitiveEvalError("paid_eval_requires_ZOEOS_ALLOW_PAID_MODEL_EVAL_1")
    if not os.getenv("OPENAI_API_KEY", "").strip():
        raise CognitiveEvalError("paid_eval_requires_OPENAI_API_KEY")


def _live_pricing_proof() -> dict[str, Any]:
    try:
        return validate_pricing_verification(
            (HERE / "profiles.json").read_bytes(), read_json(HERE / "pricing_verification.json"),
        )
    except ApprovalError as exc:
        raise CognitiveEvalError(str(exc)) from exc


def _validated_provenance(path: Path) -> dict[str, Any]:
    provenance = read_json(path)
    expected_inputs = {
        "tasks": hashlib.sha256((HERE / "tasks.json").read_bytes()).hexdigest(),
        "profiles": hashlib.sha256((HERE / "profiles.json").read_bytes()).hexdigest(),
    }
    try:
        execution = execution_fingerprints(ROOT)
    except ApprovalError as exc:
        raise CognitiveEvalError("approval_runtime_commit_unavailable") from exc
    if provenance.get("ok") is not True or provenance.get("input_sha256") != expected_inputs or provenance.get("execution_sha256") != execution:
        raise CognitiveEvalError("approval_provenance_invalid_or_inputs_changed")
    try:
        observed_commit = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT,
            check=True, capture_output=True, text=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError) as exc:
        raise CognitiveEvalError("approval_runtime_commit_unavailable") from exc
    if provenance.get("actual_checkout_sha") != observed_commit:
        raise CognitiveEvalError("approval_runtime_commit_mismatch")
    if os.getenv("GITHUB_ACTIONS") == "true":
        try:
            approved_run = actions_approval()
        except ApprovalError as exc:
            raise CognitiveEvalError(str(exc)) from exc
        if provenance.get("run_approval") != approved_run or provenance.get("request_pin") != approved_run["request_pin"]:
            raise CognitiveEvalError("approval_run_provenance_mismatch")
    return provenance


def run_live(profile: dict[str, Any], suite: dict[str, Any], *, confirm_paid: bool) -> dict[str, Any]:
    _paid_run_guard(confirm_paid)
    pricing_proof = _live_pricing_proof()
    if pricing_proof["rates"].get(profile["model"]) != profile["pricing"]:
        raise CognitiveEvalError("pricing_verification_profile_mismatch")
    transport = OpenAIResponsesTransport(
        model=profile["model"],
        reasoning_effort=profile["reasoning_effort"],
        verbosity=profile["verbosity"],
        max_output_tokens=int(profile["max_output_tokens"]),
    )
    registry = SkillRegistry([])
    orchestrator = ZoeOrchestrator(registry, ConnectivityState(False), AvatarActivityController())
    session = ZoeCognitiveSession(registry, orchestrator, transport=transport)
    records = []
    for task in suite["tasks"]:
        turn = session.respond(task["prompt"], history=task.get("history") or [])
        records.append({
            "task_id": task["id"],
            "ok": turn.ok,
            "output": turn.message,
            "provider": turn.provider,
            "model": turn.model,
            "provider_error": turn.provider_error,
            "response_id": turn.metadata.get("response_id"),
            "usage": turn.metadata.get("usage"),
            "metrics": turn.metadata.get("metrics"),
        })
    return {
        "schema_version": 1,
        "suite_id": suite["suite_id"],
        "profile_id": profile["id"],
        "records": records,
        "pricing_verification": pricing_proof,
    }


def write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ZoeOS Cognitive Core model eval harness")
    sub = parser.add_subparsers(dest="command", required=True)

    validate = sub.add_parser("validate", help="validate suite and profiles without network access")
    validate.add_argument("--json", action="store_true")

    score = sub.add_parser("score", help="score a captured raw report without network access")
    score.add_argument("report", type=Path)
    score.add_argument("--out", type=Path)

    compare = sub.add_parser("compare", help="compare two scored reports without selecting a winner")
    compare.add_argument("left", type=Path)
    compare.add_argument("right", type=Path)
    compare.add_argument("--out", type=Path)

    live = sub.add_parser("live", help="run one paid profile only after explicit approval")
    live.add_argument("--profile", required=True)
    live.add_argument("--confirm-paid", action="store_true")
    live.add_argument("--out", type=Path, required=True)
    live.add_argument("--provenance", type=Path, help="approval result carrying the checked-out execution provenance")

    args = parser.parse_args(argv)
    suite = load_suite()
    profiles = load_profiles()

    if args.command == "validate":
        payload = {
            "ok": True,
            "suite_id": suite["suite_id"],
            "tasks": len(suite["tasks"]),
            "profiles": [profile["id"] for profile in profiles["profiles"]],
            "network_used": False,
            "paid_requests": False,
        }
        print(json.dumps(payload, sort_keys=True) if args.json else payload)
        return 0

    if args.command == "score":
        result = score_report(read_json(args.report), suite, profiles)
        if args.out:
            write_json(args.out, result)
        else:
            print(json.dumps(result, indent=2, sort_keys=True))
        return 0

    if args.command == "compare":
        result = compare_reports(read_json(args.left), read_json(args.right))
        if args.out:
            write_json(args.out, result)
        else:
            print(json.dumps(result, indent=2, sort_keys=True))
        return 0

    if args.command == "live":
        _actions_run_guard()
        if os.getenv("GITHUB_ACTIONS") == "true" and args.provenance is None:
            raise CognitiveEvalError("paid_eval_actions_requires_provenance")
        profile = profile_by_id(args.profile, profiles)
        provenance = _validated_provenance(args.provenance) if args.provenance is not None else None
        raw = run_live(profile, suite, confirm_paid=args.confirm_paid)
        if provenance is not None:
            raw["provenance"] = provenance
        if "pricing_verification" not in raw:
            raw["pricing_verification"] = _live_pricing_proof()
        scored = score_report(raw, suite, profiles)
        write_json(args.out, scored)
        provider_failures = scored["summary"]["provider_failures"]
        print(json.dumps({
            "ok": provider_failures == 0,
            "profile_id": profile["id"],
            "report": str(args.out),
            "requests": len(suite["tasks"]),
            "provider_failures": provider_failures,
        }, sort_keys=True))
        return 1 if provider_failures else 0

    raise AssertionError(args.command)


if __name__ == "__main__":
    raise SystemExit(main())
