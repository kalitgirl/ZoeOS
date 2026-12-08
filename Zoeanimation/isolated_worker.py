"""POSIX one-job worker using the existing animation backend lifetime guard.

No UI routing, downloads or automatic retries. Only a host-authorized caller
may invoke this worker. A private staging directory prevents partial promotion.
"""
from __future__ import annotations

import json
import math
import os
import signal
from dataclasses import asdict
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from threading import Event

from .adapters.wan_animate_2.request import WanAnimate2Request, prepare_request
from .checkpoint_selection import CheckpointSelection
from .reviewed_component_loader import ComponentReview
from .reviewed_job import encode_reviewed_job, decode_reviewed_job
from .worker_publication import verify_staged_artifact
from .runtime_selection import RuntimeSelection, select_runtime
from .gpu_identity import GPUIdentity, verify_gpu_identity

ROOT = Path(__file__).resolve().parent.parent


def run_isolated(request: WanAnimate2Request, output: Path, *, confirm_model_load=False,
                 device="cpu", timeout=3600, cancel: Event | None = None,
                 checkpoint: CheckpointSelection | None = None,
                 external_components: dict[str, CheckpointSelection] | None = None,
                 component_review: ComponentReview | None = None,
                 runtime_selection: RuntimeSelection | None = None,
                 gpu_identity: GPUIdentity | None = None,
                 _journal_event=None) -> dict:
    if confirm_model_load is not True:
        raise ValueError("Explicit model loading consent required")
    if os.name != "posix":
        raise RuntimeError("Isolated worker currently requires POSIX")
    if type(timeout) not in (int, float) or not 0 < timeout <= 86400 or not math.isfinite(timeout):
        raise ValueError("Invalid timeout")
    if device not in ("cpu", "cuda", "mps"):
        raise ValueError("Invalid device")
    if runtime_selection is not None and (not isinstance(runtime_selection, RuntimeSelection)
            or runtime_selection.torch_device != device):
        raise ValueError("Runtime selection does not match device")
    if gpu_identity is not None and (not isinstance(gpu_identity, GPUIdentity)
            or runtime_selection is None or gpu_identity.backend != runtime_selection.backend
            or gpu_identity.device_index != runtime_selection.device_index):
        raise ValueError("GPU identity does not match runtime selection")
    if not isinstance(output, Path) or not output.is_absolute() or output.suffix.lower() not in (".mp4", ".webm"):
        raise ValueError("Expected absolute MP4/WebM output")
    plan = prepare_request(request)
    if checkpoint is not None and (not isinstance(checkpoint, CheckpointSelection) or checkpoint.model_id != plan.model_id):
        raise ValueError("Checkpoint model mismatch")
    reviewed = encode_reviewed_job(checkpoint, external_components, component_review)
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    if cancel is not None and cancel.is_set():
        return {"status": "cancelled", "generation_ready": False}
    # Staging and final output share a filesystem for no-clobber publication.
    with tempfile.TemporaryDirectory(prefix=".zoe-animation-", dir=output.parent) as directory:
        work = Path(directory)
        payload = asdict(request)
        payload.update(reference_image=plan.reference_image,
                       driving_video=plan.driving_video)
        (work / "request.json").write_text(json.dumps({"request": payload, "device": device, "checkpoint": asdict(checkpoint) if checkpoint is not None else None, "reviewed_job": reviewed, "runtime_selection": asdict(runtime_selection) if runtime_selection is not None else None, "gpu_identity": asdict(gpu_identity) if gpu_identity is not None else None}))
        if _journal_event is not None:
            _journal_event("staging", work, None)
        staged = work / ("output" + output.suffix.lower())
        result = work / "exit.json"
        read_fd, write_fd = os.pipe()
        try:
            try:
                process = subprocess.Popen(
                    [sys.executable, "-u", str(ROOT / "Zoeanimation/backend_manager.py"),
                     "--guard", str(read_fd), str(result), "--",
                     sys.executable, "-m", "Zoeanimation.isolated_worker", "--child", str(work), str(staged)],
                    cwd=ROOT, pass_fds=(read_fd,), start_new_session=True,
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    env=dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1"),
                )
            finally:
                os.close(read_fd)
            deadline = time.monotonic() + timeout
            status = "failed"
            while True:
                if cancel is not None and cancel.is_set():
                    status = "cancelled"
                    break
                if time.monotonic() >= deadline:
                    status = "timed_out"
                    break
                if result.is_file():
                    code = json.loads(result.read_text())["returncode"]
                    status = "completed" if type(code) is int and code == 0 else "failed"
                    break
                if process.poll() is not None:
                    break
                time.sleep(.05)
        finally:
            os.close(write_fd)
            if "process" in locals():
                # The existing guardian kills its own group on parent-pipe EOF.
                # Do not publish output if shutdown cannot be confirmed.
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    # The unreaped guardian still owns its PID; do not use a stale ID.
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    process.wait(timeout=5)
                    raise RuntimeError("Guardian required forced shutdown; output withheld")
        report = {"status": status, "generation_ready": False}
        if status == "completed":
            if cancel is not None and cancel.is_set():
                report["status"] = "cancelled"
                return report
            with (work / "telemetry.json").open("rb") as stream:
                raw = stream.read(2_000_001)
            if len(raw) > 2_000_000:
                raise ValueError("Worker telemetry exceeds limit")
            telemetry = json.loads(raw)
            verify_staged_artifact(staged, telemetry)
            if gpu_identity is not None:
                evidence = telemetry.get("gpu_identity_boundary_check", {})
                if evidence.get("identity") != asdict(gpu_identity) or evidence.get("matched") is not True:
                    raise ValueError("Missing matching GPU identity evidence")
            if _journal_event is not None:
                _journal_event("prepared", work, telemetry)
                verify_staged_artifact(staged, telemetry)
            if cancel is not None and cancel.is_set():
                report["status"] = "cancelled"
                return report
            os.link(staged, output)  # fails rather than overwriting an existing output
            report.update(output=str(output), telemetry=telemetry)
        return report


def _child(work: Path, staged: Path) -> None:
    from .adapters.wan_animate_2.executor import execute_plan
    from .worker_memory import WorkerMemory
    from .job_progress import ProgressWriter
    from .progress_resources import sample_resources
    progress = ProgressWriter(work)
    progress.resource_sampler = sample_resources
    progress.mark("worker_setup")
    from .worker_evidence import workload_fingerprint, review_worker_evidence
    payload = json.loads((work / "request.json").read_text())
    args = payload["request"]
    for key in ("reference_image", "driving_video"):
        args[key] = Path(args[key])
    plan = prepare_request(WanAnimate2Request(**args))
    backend = payload["device"]
    selected = payload.get("checkpoint")
    checkpoint = CheckpointSelection(**selected) if selected is not None else None
    external, review = decode_reviewed_job(checkpoint, payload.get("reviewed_job"))
    selected_runtime = payload.get("runtime_selection")
    runtime = RuntimeSelection(**selected_runtime) if selected_runtime is not None else None
    if runtime is not None and runtime.torch_device != backend:
        raise ValueError("Runtime selection does not match device")
    torch = None
    if backend == "cuda" or runtime is not None:
        import torch
    if runtime is not None:
        select_runtime(torch, runtime, bind_device=True)
    expected_gpu = payload.get("gpu_identity")
    identity = GPUIdentity(**expected_gpu) if expected_gpu is not None else None
    if identity is not None:
        if runtime is None:
            raise ValueError("GPU identity requires explicit runtime selection")
        verify_gpu_identity(torch, runtime, identity)
    before = workload_fingerprint(plan)
    memory = WorkerMemory(backend, torch)
    progress.resource_sampler = lambda: sample_resources(torch, backend=backend, device_index=memory.device)
    reports = []
    execute_plan(plan, staged, device=backend, confirm_model_load=True,
                 telemetry_sink=reports.append, synchronize_accelerator=True, checkpoint=checkpoint,
                 external_components=external, component_review=review, runtime_selection=runtime,
                 progress_sink=progress.mark)
    progress.mark("finalising")
    if len(reports) != 1:
        raise RuntimeError("Expected one validated execution report")
    if identity is not None:
        verify_gpu_identity(torch, runtime, identity)
        reports[0]["gpu_identity_boundary_check"] = {
            "identity": asdict(identity), "scope": "worker_before_and_after_execution",
            "matched": True, "continuous_identity_verified": False,
        }
    reports[0]["isolated_worker_memory"] = memory.finish()
    after = workload_fingerprint(plan)
    reports[0]["model_performance_evidence"] = review_worker_evidence(plan, before, after, reports[0])
    (work / "telemetry.json").write_text(json.dumps(reports[0], allow_nan=False))


if __name__ == "__main__":
    if len(sys.argv) != 4 or sys.argv[1] != "--child":
        raise SystemExit("Internal worker entrypoint")
    _child(Path(sys.argv[2]), Path(sys.argv[3]))
