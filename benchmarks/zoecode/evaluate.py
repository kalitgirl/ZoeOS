"""Reproducible local-model functional smoke evaluation, never a production apply."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import platform
import re
import sys
import tempfile
import time
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from zoeos_integration.zoecode_model import LocalModelResponseError, LocalModelUnavailable, LocalStructuredModel, request_context
from benchmarks.zoecode.sandbox import DockerGrader, SandboxUnavailable

HERE = Path(__file__).resolve().parent
PROFILE_FIELDS = {"model_name", "weights_sha256", "quantization", "runtime_version",
                  "context_tokens", "hardware"}
REGISTRY = {"execution_enabled": False, "tests": {"functional_cases": {
    "description": "Host-owned isolated function cases; no host code execution.",
    "argv": ["host_grader_only"], "timeout_seconds": 15, "working_directory": ".",
}}}

# Only fixed, host-defined categories enter receipts. Never emit a path, a model
# field name, exception text after a colon, or an arbitrary exception class.
SAFE_FAILURE_CODES = frozenset({
    "structured_generation_failed", "structured_generation_result_must_be_object",
    "duplicate_planned_path", "planned_path_not_declared", "duplicate_test_id", "untrusted_test_id",
    "duplicate_implementation_path", "implementation_path_not_planned", "implementation_operation_mismatch",
    "implementation_base_sha256_mismatch", "planned_files_missing_implementation",
    "implementation_invalid_base_sha256", "implementation_invalid_operation", "plan_file_invalid_operation",
    "plan_files_must_be_array", "plan_files_must_not_be_empty", "plan_too_many_files",
    "implementation_edits_must_be_array", "implementation_edits_must_not_be_empty", "implementation_too_many_files",
    "total_generated_content_too_large", "generated_diff_too_large", "no_effective_change", "no_effective_changes",
    "path_traversal_forbidden", "absolute_path_forbidden", "blocked_directory",
    "generated_secret_material_forbidden", "generated_file_too_large", "generated_content_has_binary_controls",
    "generated_content_must_be_text", "generated_content_invalid_utf8", "sensitive_path_forbidden",
    "non_text_path_forbidden", "symlink_path_forbidden", "non_normalized_path_forbidden",
    "preview_mutated_fixture", "expected_one_edit", "unexpected_edit_target",
    "local_model_response_too_large", "local_model_returned_invalid_json", "local_model_response_must_be_object",
    "local_model_response_shape_invalid", "local_model_content_must_be_json", "local_model_content_invalid_json",
    "local_model_content_must_be_object",
} | {label + suffix for label in ("spec", "plan", "plan_file", "implementation", "implementation_edit")
     for suffix in ("_must_be_object", "_missing_keys", "_unknown_keys")}
  | {label + suffix for label in ("spec_title", "spec_goal", "plan_summary", "plan_file_path", "plan_file_reason",
                                  "implementation_path", "implementation_content", "implementation_summary",
                                  "acceptance_criteria_item", "constraints_item", "out_of_scope_item", "test_ids_item")
     for suffix in ("_must_be_string", "_must_not_be_empty", "_too_long", "_contains_unsafe_control")}
  | {label + suffix for label in ("acceptance_criteria", "constraints", "out_of_scope", "test_ids")
     for suffix in ("_must_be_array", "_too_many_items")})


class EvaluationDeadlineExceeded(BaseException):
    """A host budget, not a model failure; bypasses coordinator exception wrapping."""


def safe_failure_code(exc):
    # The transport error is wrapped by the production coordinator. Its typed
    # cause can provide a fixed category without copying model text.
    source = exc.__cause__ if isinstance(exc.__cause__, LocalModelResponseError) else exc
    prefix = str(source).partition(":")[0]
    return prefix if prefix in SAFE_FAILURE_CODES else "validation_rejected"


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                    ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def file_digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_json(path):
    with Path(path).open("rb") as stream:
        data = stream.read(4_000_001)
    if len(data) > 4_000_000:
        raise ValueError("json_input_too_large")
    return json.loads(data)


def validate_profile(profile):
    if not isinstance(profile, dict) or set(profile) != PROFILE_FIELDS:
        raise ValueError("model_profile_fields_invalid")
    for key in PROFILE_FIELDS - {"context_tokens"}:
        value = profile[key]
        if not isinstance(value, str) or not 1 <= len(value) <= 300 or any(ord(c) < 32 for c in value):
            raise ValueError("invalid_profile_" + key)
    if not re.fullmatch(r"[0-9a-f]{64}", profile["weights_sha256"]):
        raise ValueError("invalid_weights_sha256")
    if type(profile["context_tokens"]) is not int or not 1024 <= profile["context_tokens"] <= 2_000_000:
        raise ValueError("invalid_context_tokens")
    return dict(profile)


def load_coding():
    pointer = read_json(ROOT / "modules/ZoeCode/CURRENT.json")
    version = pointer.get("version", "")
    if not isinstance(version, str) or not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("invalid_zoecode_version")
    relative = "modules/ZoeCode/v" + version
    if pointer.get("path") != relative:
        raise ValueError("invalid_zoecode_pointer")
    package = ROOT / relative / "zoeos_integration/coding"
    name = "_zoecode_benchmark_" + uuid.uuid4().hex
    spec = importlib.util.spec_from_file_location(name, package / "__init__.py",
                                                 submodule_search_locations=[str(package)])
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module, package


def source_fingerprint(package):
    files = list(package.glob("*.py")) + list(HERE.glob("*.py")) + [
        HERE / "tasks.json", ROOT / "zoeos_integration/zoecode_model.py",
        ROOT / "zoeos_integration/zoecode_host.py",
        ROOT / "modules/ZoeCode/CURRENT.json",
    ]
    return digest({p.relative_to(ROOT).as_posix(): file_digest(p) for p in sorted(files)})


def percentile(values, proportion):
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(0, math.ceil(len(ordered) * proportion) - 1)]


def summarize(rows, complete):
    timings = [row["total_seconds"] for row in rows]
    return {
        "attempted": len(rows),
        "valid_previews": sum(row["preview_valid"] for row in rows),
        "tasks_resolved": sum(row["passed"] is True for row in rows),
        "resolved_fraction": (sum(row["passed"] is True for row in rows) / len(rows)) if rows and complete else None,
        "end_to_end_seconds_p50": percentile(timings, .5),
        "end_to_end_seconds_p95": percentile(timings, .95),
        "time_to_first_token_seconds": None,
        "peak_model_ram_bytes": None, "peak_model_vram_bytes": None,
        "model_decode_tokens_per_second": None, "energy_joules": None,
        "tool_call_accuracy": None, "production_apply_safety_rate": None,
    }


def seal_report(report):
    """Independent JSON snapshot; callbacks cannot mutate the active report."""
    snapshot = json.loads(json.dumps(report, allow_nan=False))
    snapshot.pop("report_sha256", None)
    snapshot["summary"] = summarize(snapshot["rows"], snapshot["status"] == "complete")
    snapshot["report_sha256"] = digest(snapshot)
    return snapshot


def evaluate(profile, weights, image_id, *, endpoint="http://127.0.0.1:8089/v1/chat/completions",
             repeats=3, seed=0, max_tokens=2048, timeout_seconds=120, progress=None,
             _model=None, _grader=None):
    """Injected dependencies are always labelled synthetic, even if they return success."""
    profile = validate_profile(profile)
    if type(repeats) is not int or not 1 <= repeats <= 10:
        raise ValueError("repeats_must_be_1_to_10")
    model = _model if _model is not None else LocalStructuredModel(
        endpoint, model_name=profile["model_name"], seed=seed, max_tokens=max_tokens,
        temperature=0, timeout_seconds=timeout_seconds)
    grader = _grader if _grader is not None else DockerGrader(image_id)
    coding, package = load_coding()

    class EndpointFailure(coding.CodingPreviewError):
        """Preserve infrastructure classification across the coordinator boundary."""

    suite = read_json(HERE / "tasks.json")
    source_sha = source_fingerprint(package)
    report = {
        "schema_version": 1, "run_id": uuid.uuid4().hex,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "evidence_kind": "synthetic_self_test" if _model is not None or _grader is not None else "local_model_endpoint",
        "status": "running", "blocker": None, "active_attempt": None,
        "suite_id": suite["suite_id"], "suite_sha256": digest(suite), "source_sha256": source_sha,
        "model_profile": profile, "weights_file_verified": False, "loaded_model_identity_verified": False,
        "grader_image_id": image_id,
        "settings": {"repeats": repeats, "seed": seed, "max_tokens": max_tokens,
                     "temperature": 0, "timeout_seconds": model.timeout_seconds},
        "host": {"system": platform.system(), "machine": platform.machine(), "python": platform.python_version()},
        "expected_attempts": repeats * len(suite["tasks"]), "rows": [],
        "task_ids": [task["id"] for task in suite["tasks"]],
        "limits": ["Public development smoke suite, not held-out or a public benchmark score.",
                   "Local artifact hash does not attest which weights the server loaded.",
                   "Hardware/runtime/quantization/context are operator-declared, not probed.",
                   "Non-streaming requests cannot measure time to first token or decode throughput.",
                   "No production apply or general tool-use accuracy is measured.",
                   "Container limits are not measured model memory or energy use.",
                   "A report checksum detects edits, not a dishonest report author."],
        "claims": {"codex_parity_established": False, "local_model_superiority_established": False},
    }

    def checkpoint():
        if progress is not None:
            # Preserve the progress callback contract: every snapshot is
            # incomplete, even after evaluation, until shutdown is confirmed.
            progress(seal_report({**report, "status": "incomplete",
                                  "blocker": report["blocker"] or "evaluation_in_progress"}))

    checkpoint()
    try:
        if not Path(weights).is_file() or file_digest(weights) != profile["weights_sha256"]:
            raise ValueError("weights_artifact_missing_or_hash_mismatch")
        report["weights_file_verified"] = True
        grader.preflight()
        if model.health().get("ok") is not True:
            raise ValueError("local_model_not_ready")
    except (OSError, ValueError, SandboxUnavailable) as exc:
        report["status"] = "blocked"
        report["blocker"] = str(exc) if isinstance(exc, (ValueError, SandboxUnavailable)) else type(exc).__name__
    except EvaluationDeadlineExceeded:
        report["status"], report["blocker"] = "incomplete", "time_budget_exhausted"
    else:
        for repeat in range(repeats):
            for task in suite["tasks"]:
                started = time.perf_counter()
                row = {"task_id": task["id"], "repeat": repeat, "preview_valid": False,
                       "passed": False, "failure_kind": None, "failure_code": None, "failure_stage": None,
                       "calls": [], "proposal_sha256": None,
                       "generation_seconds": None, "grading_seconds": None, "total_seconds": None}
                phase = "fixture_setup"
                report["active_attempt"] = {"task_id": task["id"], "repeat": repeat}
                checkpoint()

                def generate(stage, payload, schema):
                    nonlocal phase
                    phase = stage
                    call_start = time.perf_counter()
                    call = {"stage": stage, "returned_object": False}
                    try:
                        output = model.generate(stage, payload, schema)
                        call["returned_object"] = isinstance(output, dict)
                        return output
                    except LocalModelUnavailable as exc:
                        raise EndpointFailure("local_model_unavailable") from exc
                    finally:
                        call["seconds"] = time.perf_counter() - call_start
                        observation = getattr(model, "last_observation", {})
                        call["usage_reported_by_server"] = observation.get("usage_reported_by_server")
                        # Preserve truncation evidence without retaining generated text.
                        reason = observation.get("finish_reason")
                        call["finish_reason"] = reason if reason in ("stop", "length", "content_filter", "tool_calls") else None
                        row["calls"].append(call)

                try:
                    with tempfile.TemporaryDirectory(prefix="zoecode-eval-") as temporary:
                        workspace = Path(temporary)
                        target = workspace / "solution.py"
                        target.write_text(task["source"], encoding="utf-8")
                        coordinator = coding.CodingPreviewCoordinator(workspace, generate, trusted_tests=REGISTRY)
                        with request_context(task["prompt"]):
                            preview = coordinator.preview(task["prompt"], declared_paths=["solution.py"])
                        row["generation_seconds"] = time.perf_counter() - started
                        phase = "preview_validation"
                        if target.read_text(encoding="utf-8") != task["source"]:
                            raise ValueError("preview_mutated_fixture")
                        if len(preview["proposed_edits"]) != 1:
                            raise ValueError("expected_one_edit")
                        edit = preview["proposed_edits"][0]
                        if edit["path"] != "solution.py" or edit["operation"] != "update":
                            raise ValueError("unexpected_edit_target")
                        row["preview_valid"] = True
                        row["proposal_sha256"] = edit["proposed_sha256"]
                        grade_start = time.perf_counter()
                        phase = "grading"
                        outcome = grader.grade(edit["content"], task)
                        row["grading_seconds"] = time.perf_counter() - grade_start
                        row["passed"] = outcome["passed"] is True
                        row["failure_kind"] = None if row["passed"] else outcome["reason"]
                        row["failure_code"] = None if row["passed"] else "functional_checks_failed"
                except EndpointFailure:
                    row["passed"] = None
                    row["failure_kind"] = row["failure_code"] = "local_model_unavailable"
                    report["status"] = "incomplete"
                    report["blocker"] = "local_model_unavailable"
                except EvaluationDeadlineExceeded:
                    row["passed"] = None
                    row["failure_kind"] = row["failure_code"] = "time_budget_exhausted"
                    report["status"], report["blocker"] = "incomplete", "time_budget_exhausted"
                except (SandboxUnavailable, OSError) as exc:
                    row["passed"] = None
                    row["failure_kind"] = type(exc).__name__
                    row["failure_code"] = "grader_or_host_failure"
                    report["status"] = "incomplete"
                    report["blocker"] = "grader_or_host_failure"
                except (coding.CodingPreviewError, ValueError) as exc:
                    # Never retain model output, prompts, raw paths or exceptions with source.
                    row["failure_kind"] = type(exc).__name__
                    row["failure_code"] = safe_failure_code(exc)
                except BaseException:
                    row["passed"] = None
                    row["failure_kind"] = row["failure_code"] = "interrupted"
                    report["status"], report["blocker"] = "incomplete", "interrupted"
                    raise
                finally:
                    row["failure_stage"] = phase if row["passed"] is not True else None
                    row["total_seconds"] = time.perf_counter() - started
                    report["rows"].append(row)
                    report["active_attempt"] = None
                    # Outside the coordinator's model-error handler: disk errors
                    # must stop the run, never masquerade as a model rejection.
                    checkpoint()
                if report["status"] == "incomplete":
                    break
            if report["status"] == "incomplete":
                break
        try:
            if source_fingerprint(package) != source_sha:
                report["status"], report["blocker"] = "incomplete", "evaluation_source_changed"
            if file_digest(weights) != profile["weights_sha256"]:
                report["status"], report["blocker"] = "incomplete", "weights_artifact_changed"
        except OSError:
            report["status"], report["blocker"] = "incomplete", "evaluation_artifact_unavailable"
        except EvaluationDeadlineExceeded:
            report["status"], report["blocker"] = "incomplete", "time_budget_exhausted"
        if report["status"] == "running":
            report["status"] = "complete"
    checkpoint()
    return seal_report(report)


def validate_report(report):
    body = dict(report)
    claimed = body.pop("report_sha256", None)
    if claimed != digest(body):
        raise ValueError("report_checksum_mismatch")
    if body["schema_version"] != 1 or body["status"] != "complete":
        raise ValueError("complete_v1_report_required")
    if body["evidence_kind"] != "local_model_endpoint" or body["weights_file_verified"] is not True:
        raise ValueError("real_endpoint_and_verified_artifact_required")
    if body["claims"] != {"codex_parity_established": False, "local_model_superiority_established": False}:
        raise ValueError("unsupported_claims")
    rows = body["rows"]
    if not rows or len(rows) != body["expected_attempts"]:
        raise ValueError("missing_attempts")
    validate_profile(body["model_profile"])
    repeats = body["settings"]["repeats"]
    task_ids = body["task_ids"]
    if type(repeats) is not int or not 1 <= repeats <= 10 or not isinstance(task_ids, list) or not task_ids:
        raise ValueError("invalid_workload")
    if not all(isinstance(task, str) and re.fullmatch(r"[a-z0-9_]{1,80}", task) for task in task_ids):
        raise ValueError("invalid_task_ids")
    if len(set(task_ids)) != len(task_ids) or body["expected_attempts"] != repeats * len(task_ids):
        raise ValueError("invalid_workload_size")
    keys = {(row["task_id"], row["repeat"]) for row in rows}
    if len(keys) != len(rows):
        raise ValueError("duplicate_attempts")
    if keys != {(task, repeat) for task in task_ids for repeat in range(repeats)}:
        raise ValueError("missing_or_unexpected_attempts")
    for row in rows:
        if type(row["passed"]) is not bool or type(row["preview_valid"]) is not bool:
            raise ValueError("invalid_attempt_outcome")
        if row["passed"] and not row["preview_valid"]:
            raise ValueError("pass_without_valid_preview")
        if type(row["total_seconds"]) not in (int, float) or not math.isfinite(row["total_seconds"]) or row["total_seconds"] < 0:
            raise ValueError("invalid_timing")
    if body["summary"] != summarize(rows, True):
        raise ValueError("summary_mismatch")


def compare(previous, current):
    for report in (previous, current):
        validate_report(report)
    keys = ("suite_id", "suite_sha256", "source_sha256", "grader_image_id", "settings", "host", "task_ids")
    mismatches = [key for key in keys if previous[key] != current[key]]
    for key in ("hardware", "runtime_version", "context_tokens"):
        if previous["model_profile"][key] != current["model_profile"][key]:
            mismatches.append("model_profile." + key)
    previous_rows = {(r["task_id"], r["repeat"]): r for r in previous["rows"]}
    current_rows = {(r["task_id"], r["repeat"]): r for r in current["rows"]}
    if previous_rows.keys() != current_rows.keys():
        mismatches.append("attempt_ids")
    if mismatches:
        raise ValueError("incomparable_runs:" + ",".join(mismatches))
    return {
        "scope": "paired_public_smoke_suite_only",
        "previous_report_sha256": previous["report_sha256"],
        "current_report_sha256": current["report_sha256"],
        "resolved_fraction_delta": current["summary"]["resolved_fraction"] - previous["summary"]["resolved_fraction"],
        "regressions": [{"task_id": k[0], "repeat": k[1]} for k in sorted(previous_rows)
                        if previous_rows[k]["passed"] and not current_rows[k]["passed"]],
        "improvements": [{"task_id": k[0], "repeat": k[1]} for k in sorted(previous_rows)
                         if not previous_rows[k]["passed"] and current_rows[k]["passed"]],
        "p50_seconds_delta": current["summary"]["end_to_end_seconds_p50"] - previous["summary"]["end_to_end_seconds_p50"],
        "codex_parity_established": False, "local_model_superiority_established": False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run")
    run.add_argument("--profile", required=True)
    run.add_argument("--weights", required=True)
    run.add_argument("--grader-image", required=True)
    run.add_argument("--endpoint", default="http://127.0.0.1:8089/v1/chat/completions")
    run.add_argument("--repeats", type=int, default=3)
    run.add_argument("--seed", type=int, default=0)
    run.add_argument("--max-tokens", type=int, default=2048)
    run.add_argument("--timeout-seconds", type=float, default=120)
    run.add_argument("--output", required=True)
    comparison = commands.add_parser("compare")
    comparison.add_argument("previous")
    comparison.add_argument("current")
    args = parser.parse_args(argv)
    try:
        if args.command == "compare":
            print(json.dumps(compare(read_json(args.previous), read_json(args.current)), indent=2))
            return 0
        # Exclusive creation: never overwrite a prior benchmark or other user file.
        with Path(args.output).open("x", encoding="utf-8") as output:
            report = evaluate(read_json(args.profile), args.weights, args.grader_image,
                              endpoint=args.endpoint, repeats=args.repeats, seed=args.seed,
                              max_tokens=args.max_tokens, timeout_seconds=args.timeout_seconds)
            json.dump(report, output, indent=2, allow_nan=False)
            output.write("\n")
        print(json.dumps({"status": report["status"], "blocker": report["blocker"],
                          "summary": report["summary"]}, indent=2))
        return 0 if report["status"] == "complete" else 2
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print("Evaluation failed: " + type(exc).__name__, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
