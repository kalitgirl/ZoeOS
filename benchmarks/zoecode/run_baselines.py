"""Run a pinned pair of CPU coding models sequentially, without provider keys.

Only the verified llama.cpp runtime runs on the host. Proposed Python code stays
inside evaluate.py's Docker grader. This runner does not train or promote models.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import signal
import socket
import subprocess
import sys
import tarfile
import time
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from benchmarks.zoecode import evaluate as bench
from benchmarks.zoecode.sandbox import DockerGrader, SandboxUnavailable, bounded_run
from zoeos_integration.zoecode_model import LocalStructuredModel

HERE = Path(__file__).resolve().parent
PORT = 8089
ENDPOINT = f"http://127.0.0.1:{PORT}/v1/chat/completions"
SESSION_SECONDS = 75 * 60
DIAGNOSTIC_SECONDS = 10 * 60
SHA256 = re.compile(r"[0-9a-f]{64}")


class BaselineError(RuntimeError):
    """A bounded setup failure, never a coding-model failure."""


class BudgetExpired(bench.EvaluationDeadlineExceeded):
    """Not swallowed by the coordinator's model-output exception handling."""


def validate_manifest(value):
    if not isinstance(value, dict) or set(value) != {
            "schema_version", "runtime", "models", "settings", "grader_image"}:
        raise ValueError("invalid_manifest_fields")
    if type(value["schema_version"]) is not int or value["schema_version"] != 1:
        raise ValueError("invalid_manifest_version")
    runtime = value["runtime"]
    if not isinstance(runtime, dict) or set(runtime) != {"version", "url", "sha256", "size_bytes"}:
        raise ValueError("invalid_runtime_fields")
    if not isinstance(runtime["version"], str) or not re.fullmatch(r"b[1-9][0-9]{0,7}", runtime["version"]):
        raise ValueError("runtime_version_not_pinned")
    version = runtime["version"]
    expected_url = (f"https://github.com/ggml-org/llama.cpp/releases/download/{version}/"
                    f"llama-{version}-bin-ubuntu-x64.tar.gz")
    if runtime["url"] != expected_url:
        raise ValueError("runtime_url_not_official_pinned_cpu_release")
    _validate_artifact(runtime, 200_000_000)
    models = value["models"]
    if not isinstance(models, list) or len(models) != 2:
        raise ValueError("exactly_two_models_required")
    for model in models:
        if not isinstance(model, dict) or set(model) != {"id", "url", "sha256", "size_bytes", "quantization"}:
            raise ValueError("invalid_model_fields")
        if not isinstance(model["id"], str) or not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,79}", model["id"]):
            raise ValueError("invalid_model_id")
        if not isinstance(model["quantization"], str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", model["quantization"]):
            raise ValueError("invalid_model_quantization")
        if not isinstance(model["url"], str) or not re.fullmatch(
                r"https://huggingface\.co/Qwen/[A-Za-z0-9_-][A-Za-z0-9._-]*/resolve/"
                r"[0-9a-f]{40}/[A-Za-z0-9_-][A-Za-z0-9._-]*\.gguf", model["url"]):
            raise ValueError("model_url_not_official_pinned_revision")
        _validate_artifact(model, 10_000_000_000)
    if len({m["id"] for m in models}) != 2 or len({m["sha256"] for m in models}) != 2:
        raise ValueError("distinct_models_required")
    limits = {"context_tokens": (1024, 32768), "threads": (1, 64), "repeats": (1, 10),
              "max_tokens": (64, 8192), "timeout_seconds": (1, 600)}
    settings = value["settings"]
    if not isinstance(settings, dict) or set(settings) != set(limits):
        raise ValueError("invalid_settings_fields")
    for key, (minimum, maximum) in limits.items():
        if type(settings[key]) is not int or not minimum <= settings[key] <= maximum:
            raise ValueError("invalid_setting_" + key)
    if not isinstance(value["grader_image"], str) or not re.fullmatch(r"python@sha256:[0-9a-f]{64}", value["grader_image"]):
        raise ValueError("grader_manifest_digest_required")
    return value


def _validate_artifact(artifact, maximum):
    if not isinstance(artifact["sha256"], str) or not SHA256.fullmatch(artifact["sha256"]):
        raise ValueError("artifact_hash_required")
    if type(artifact["size_bytes"]) is not int or not 1 <= artifact["size_bytes"] <= maximum:
        raise ValueError("invalid_artifact_size")


@contextmanager
def budget(seconds):
    """Linux runner wall-clock bound, including slow reads and model calls."""
    if not hasattr(signal, "setitimer"):
        raise BaselineError("linux_runner_required")
    if seconds <= 0:
        raise BudgetExpired()

    def expired(signum, frame):
        raise BudgetExpired()

    previous_handler = signal.signal(signal.SIGALRM, expired)
    previous_timer = signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous_handler)
        if previous_timer != (0.0, 0.0):
            signal.setitimer(signal.ITIMER_REAL, *previous_timer)


def download(artifact, target, *, timeout_seconds=600):
    """Never reuse or execute partial downloads; hash every downloaded byte."""
    target = Path(target)
    partial = target.with_name(target.name + ".partial")
    if target.exists() or partial.exists():
        raise BaselineError("download_destination_exists")
    try:
        with budget(timeout_seconds), urlopen(Request(artifact["url"], headers={
                "User-Agent": "ZoeCode-pinned-baseline/1", "Accept-Encoding": "identity"}), timeout=30) as response:
            final = urlsplit(response.geturl())
            if final.scheme != "https" or final.username or final.password:
                raise BaselineError("insecure_download_redirect")
            declared_size = response.headers.get("Content-Length")
            if declared_size is not None and int(declared_size) != artifact["size_bytes"]:
                raise BaselineError("artifact_size_mismatch")
            size, checksum = 0, hashlib.sha256()
            with partial.open("xb") as output:
                while True:
                    chunk = response.read1(min(1_048_576, artifact["size_bytes"] + 1 - size))
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > artifact["size_bytes"]:
                        raise BaselineError("artifact_size_mismatch")
                    checksum.update(chunk)
                    output.write(chunk)
            if size != artifact["size_bytes"] or checksum.hexdigest() != artifact["sha256"]:
                raise BaselineError("artifact_size_or_hash_mismatch")
            partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)


def extract_runtime(archive, destination):
    """Extraction is allowed only after the caller verifies the pinned archive."""
    destination = Path(destination)
    destination.mkdir()
    with tarfile.open(archive, "r:gz") as bundle:
        members = bundle.getmembers()
        if len(members) > 2000 or sum(m.size for m in members) > 1_000_000_000:
            raise BaselineError("runtime_archive_too_large")
        bundle.extractall(destination, members=members, filter="data")
    matches = [path for path in destination.rglob("llama-server") if path.is_file() and not path.is_symlink()]
    if len(matches) != 1 or not os.access(matches[0], os.X_OK):
        raise BaselineError("runtime_server_not_found")
    return matches[0]


def hardware_info():
    cpu = platform.processor() or "unknown"
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                cpu = line.split(":", 1)[1].strip()
                break
        memory = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except (OSError, ValueError):
        memory = None
    return {"system": platform.system(), "machine": platform.machine(), "cpu": cpu[:120],
            "logical_cpus": os.cpu_count(), "physical_ram_bytes": memory}


def require_free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        try:
            probe.bind(("127.0.0.1", PORT))
        except OSError as exc:
            raise BaselineError("model_port_in_use") from exc


def server_command(binary, weights, model, settings):
    return [str(binary), "--model", str(weights), "--alias", model["id"], "--host", "127.0.0.1",
            "--port", str(PORT), "--ctx-size", str(settings["context_tokens"]), "--parallel", "1",
            "--threads", str(settings["threads"]), "--threads-batch", str(settings["threads"]),
            "--n-gpu-layers", "0", "--cache-ram", "0", "--no-webui", "--log-disable"]


def runtime_environment(binary):
    return {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "LD_LIBRARY_PATH": str(Path(binary).parent)}


def wait_ready(process, model_id, *, timeout_seconds=180):
    started = time.monotonic()
    client = LocalStructuredModel(ENDPOINT, model_name=model_id, timeout_seconds=2)
    while time.monotonic() - started < timeout_seconds:
        if process.poll() is not None:
            raise BaselineError("model_server_exited_before_ready")
        if client.health().get("ok") is True:
            if process.poll() is not None:
                raise BaselineError("model_server_exited_before_ready")
            return time.monotonic() - started
        time.sleep(.5)
    raise BaselineError("model_startup_timeout")


def stop_server(process):
    if process is None:
        return
    if process.poll() is None:
        try:
            process.terminate()
        except ProcessLookupError:
            pass
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            try:
                process.kill()
            except ProcessLookupError:
                pass
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired as exc:
                raise BaselineError("model_server_cleanup_unconfirmed") from exc
    else:
        process.wait(timeout=1)


@contextmanager
def supervised_server(binary, weights, model, settings):
    require_free_port()
    process = None
    try:
        process = subprocess.Popen(server_command(binary, weights, model, settings), shell=False,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   env=runtime_environment(binary))
        yield process
    finally:
        stop_server(process)


def _fresh_directory(path):
    path = Path(path).resolve()
    path.mkdir(parents=True, exist_ok=True)
    if any(path.iterdir()):
        raise ValueError("fresh_empty_directory_required")
    return path


def save_json(path, value):
    path = Path(path)
    temporary = path.with_name(path.name + ".pending")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def retain_incomplete_report(path, blocker):
    """Keep the last sealed checkpoint when setup/cleanup interrupts evaluate.

    Partial receipts can never enter comparison. In particular, a completed
    evaluation is invalidated if stopping its model process was unconfirmed.
    """
    path = Path(path)
    if not path.is_file():
        return False
    report = bench.read_json(path)
    body = dict(report)
    if body.pop("report_sha256", None) != bench.digest(body):
        raise BaselineError("checkpoint_checksum_mismatch")
    report["status"], report["blocker"] = "incomplete", blocker
    save_json(path, bench.seal_report(report))
    return True


def _progress(model, status):
    print(json.dumps({"model": model, "status": status}), flush=True)


def verify_grader(image_id, manifest_digest):
    grader = DockerGrader(image_id)
    if not grader.docker:
        raise BaselineError("docker_unavailable_no_host_fallback")
    inspected = bounded_run([grader.docker, "image", "inspect", "--format", "{{json .RepoDigests}}", image_id],
                            timeout=15, max_output=4096)
    if inspected["returncode"] != 0 or inspected["timed_out"] or inspected["output_limit"]:
        raise BaselineError("grader_digest_probe_failed")
    try:
        digests = json.loads(inspected["output"])
    except (ValueError, UnicodeDecodeError) as exc:
        raise BaselineError("grader_digest_probe_failed") from exc
    if not isinstance(digests, list) or not any(value in digests for value in (
            manifest_digest, "docker.io/library/" + manifest_digest)):
        raise BaselineError("grader_manifest_digest_mismatch")
    grader.preflight()


def run(manifest_path, work_dir, output_dir, grader_image, *, diagnostic_model=None):
    manifest = validate_manifest(bench.read_json(manifest_path))
    models = manifest["models"]
    settings = dict(manifest["settings"])
    session_seconds = SESSION_SECONDS
    if diagnostic_model is not None:
        models = [model for model in models if model["id"] == diagnostic_model]
        if len(models) != 1:
            raise ValueError("diagnostic_model_must_be_in_pinned_manifest")
        settings["repeats"] = 1
        session_seconds = DIAGNOSTIC_SECONDS
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", grader_image):
        raise ValueError("immutable_local_grader_image_id_required")
    work, output = Path(work_dir).resolve(), Path(output_dir).resolve()
    if work == output or work in output.parents or output in work.parents:
        raise ValueError("separate_work_and_output_directories_required")
    work, output = _fresh_directory(work), _fresh_directory(output)
    started, deadline = time.monotonic(), time.monotonic() + session_seconds
    hardware = hardware_info()
    session = {"schema_version": 1,
               "evidence_kind": "supervised_local_cpu_diagnostic" if diagnostic_model is not None else "supervised_local_cpu_baselines",
               "selected_model_ids": [model["id"] for model in models],
               "created_at": datetime.now(timezone.utc).isoformat(), "status": "running", "blocker": None,
               "manifest_sha256": bench.file_digest(manifest_path),
               "git_commit": os.environ.get("ZOECODE_SOURCE_COMMIT") or os.environ.get("GITHUB_SHA"),
               "hardware_probed": hardware, "settings": settings, "runtime": manifest["runtime"],
               "session_budget_seconds": session_seconds,
               "grader_manifest_digest": manifest["grader_image"], "grader_image_id": grader_image,
               "launch": {"host": "127.0.0.1", "port": PORT, "parallel": 1, "gpu_layers": 0,
                          "cache_ram_mib": 0, "threads": settings["threads"], "threads_batch": settings["threads"]},
               "loaded_model_identity_verified": False, "models": [], "comparison": None,
               "limits": ["Public three-task smoke suite; not a held-out capability benchmark.",
                          "The supervised command binds an artifact path; server-loaded weights are not attested.",
                          "Physical RAM is host capacity, not measured model peak memory.",
                          "CPU-only GitHub runner timings are not GPU performance estimates."]}
    checkpoint = lambda: save_json(output / "session.json", session)
    checkpoint()
    reports = []
    try:
        if hardware["system"] != "Linux" or hardware["machine"] not in ("x86_64", "AMD64"):
            raise BaselineError("linux_x64_runner_required")
        verify_grader(grader_image, manifest["grader_image"])
        archive = work / "llama-runtime.tar.gz"
        download(manifest["runtime"], archive, timeout_seconds=min(300, deadline - time.monotonic()))
        binary = extract_runtime(archive, work / "runtime")
        # This is the hash-verified upstream binary, not a generated command.
        try:
            version = subprocess.run([str(binary), "--version"], stdin=subprocess.DEVNULL,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=10,
                                     env=runtime_environment(binary), shell=False)
        except subprocess.TimeoutExpired as exc:
            raise BaselineError("runtime_version_probe_timeout") from exc
        if version.returncode != 0 or len(version.stdout) > 4096 or not re.search(
                rb"\b" + manifest["runtime"]["version"][1:].encode() + rb"\b", version.stdout):
            raise BaselineError("runtime_version_probe_failed")
        session["runtime_version_probe"] = {"build": manifest["runtime"]["version"],
                                            "binary_sha256": bench.file_digest(binary)}
        checkpoint()
        profile_hardware = (f"{hardware['cpu']}; {hardware['machine']}; logical_cpus={hardware['logical_cpus']}; "
                            f"physical_ram_bytes={hardware['physical_ram_bytes']}; threads={settings['threads']}; "
                            "gpu_layers=0; parallel=1; cache_ram_mib=0")
        for index, model in enumerate(models):
            row = {"id": model["id"], "status": "downloading", "failure_stage": None,
                   "blocker": None, "startup_seconds": None, "report_file": None,
                   "artifact_sha256": model["sha256"], "artifact_size_bytes": model["size_bytes"]}
            session["models"].append(row)
            checkpoint()
            _progress(model["id"], row["status"])
            weights = work / (model["id"] + ".gguf")
            report_path = output / (model["id"] + ".report.json")

            def save_report_checkpoint(report):
                # evaluate finishes inside the server context. Never leave a
                # scoreable checkpoint if a hard stop happens during cleanup.
                if report["status"] == "complete":
                    report = bench.seal_report({**report, "status": "running", "blocker": "model_cleanup_pending"})
                save_json(report_path, report)
                row["report_file"] = report_path.name
                checkpoint()
                print(json.dumps({"model": model["id"], "status": "evaluating",
                                  "attempted": report["summary"]["attempted"],
                                  "expected_attempts": report["expected_attempts"]}), flush=True)

            try:
                # Give each remaining model a fair share; reserve cleanup/report time.
                allowance = (deadline - time.monotonic() - 30) / (len(models) - index)
                if allowance <= 0:
                    raise BudgetExpired()
                model_deadline = time.monotonic() + allowance
                download(model, weights, timeout_seconds=min(600, allowance))
                row["status"] = "starting"
                checkpoint()
                profile = {"model_name": model["id"], "weights_sha256": model["sha256"],
                           "quantization": model["quantization"], "context_tokens": settings["context_tokens"],
                           "runtime_version": "llama.cpp " + manifest["runtime"]["version"] + " sha256:" + manifest["runtime"]["sha256"],
                           "hardware": profile_hardware}
                bench.validate_profile(profile)
                save_json(output / (model["id"] + ".profile.json"), profile)
                with supervised_server(binary, weights, model, settings) as process:
                    with budget(min(180, model_deadline - time.monotonic())):
                        row["startup_seconds"] = wait_ready(process, model["id"])
                    row["status"] = "evaluating"
                    checkpoint()
                    _progress(model["id"], row["status"])
                    with budget(model_deadline - time.monotonic()):
                        report = bench.evaluate(profile, weights, grader_image, endpoint=ENDPOINT,
                                                repeats=settings["repeats"], seed=0, max_tokens=settings["max_tokens"],
                                                timeout_seconds=settings["timeout_seconds"],
                                                progress=save_report_checkpoint)
                if report["status"] != "complete":
                    row["failure_stage"] = "evaluating"
                row["status"], row["blocker"] = report["status"], report["blocker"]
                row["report_file"] = model["id"] + ".report.json"
                save_json(output / row["report_file"], report)
                reports.append(report)
                print(json.dumps({"model": model["id"], "status": row["status"], "summary": report["summary"]}), flush=True)
            except (BudgetExpired, OSError, ValueError, BaselineError, SandboxUnavailable) as exc:
                row["failure_stage"] = row["status"]
                row["status"] = "incomplete"
                row["blocker"] = "time_budget_exhausted" if isinstance(exc, BudgetExpired) else (
                    str(exc) if isinstance(exc, (BaselineError, SandboxUnavailable)) else type(exc).__name__)
                if retain_incomplete_report(report_path, row["blocker"]):
                    row["report_file"] = report_path.name
                print(json.dumps({"model": model["id"], "status": row["status"],
                                  "blocker": row["blocker"], "failure_stage": row["failure_stage"]}), flush=True)
                if row["blocker"] == "model_server_cleanup_unconfirmed":
                    raise
            except BaseException:
                row["failure_stage"] = row["status"]
                row["status"], row["blocker"] = "incomplete", "interrupted"
                if retain_incomplete_report(report_path, row["blocker"]):
                    row["report_file"] = report_path.name
                raise
            finally:
                weights.unlink(missing_ok=True)
                checkpoint()
            _progress(model["id"], row["status"])
        if diagnostic_model is not None:
            if len(reports) == 1 and reports[0]["status"] == "complete":
                bench.validate_report(reports[0])
                session["status"] = "complete"
            else:
                session["status"], session["blocker"] = "incomplete", "complete_diagnostic_report_required"
        elif len(reports) == 2 and all(report["status"] == "complete" for report in reports):
            session["comparison"] = bench.compare(*reports)
            session["status"] = "complete"
        else:
            session["status"], session["blocker"] = "incomplete", "two_complete_comparable_reports_required"
    except (BudgetExpired, OSError, ValueError, BaselineError, SandboxUnavailable, tarfile.TarError) as exc:
        session["status"] = "incomplete"
        session["blocker"] = "time_budget_exhausted" if isinstance(exc, BudgetExpired) else (
            str(exc) if isinstance(exc, (BaselineError, SandboxUnavailable)) else type(exc).__name__)
    except BaseException:
        session["status"], session["blocker"] = "incomplete", "interrupted"
        raise
    finally:
        session["elapsed_seconds"] = time.monotonic() - started
        checkpoint()
    return session


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", default=str(HERE / "cpu_baselines.json"))
    parser.add_argument("--work-dir", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--grader-image", required=True)
    parser.add_argument("--diagnostic-model", help="One pinned model, one repeat per task, ten-minute session; no comparison")
    args = parser.parse_args(argv)
    try:
        session = run(args.manifest, args.work_dir, args.output_dir, args.grader_image,
                      diagnostic_model=args.diagnostic_model)
    except (OSError, ValueError, BaselineError) as exc:
        print(json.dumps({"status": "blocked", "error": type(exc).__name__}), flush=True)
        return 2
    print(json.dumps({"status": session["status"], "blocker": session["blocker"]}), flush=True)
    return 0 if session["status"] == "complete" else 2


if __name__ == "__main__":
    raise SystemExit(main())
