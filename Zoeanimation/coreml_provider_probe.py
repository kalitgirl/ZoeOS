"""Optional CoreML operator-assignment diagnostic; provider presence is not GPU evidence."""
from __future__ import annotations
import json
import tempfile
from pathlib import Path
from .onnx_cpu_probe import _graph


def probe(*, size=256, compute_units="CPUAndGPU"):
    if type(size) is not int or not 1 <= size <= 512 or compute_units not in ("CPUOnly", "CPUAndGPU"):
        raise ValueError("Unsupported diagnostic configuration")
    report = dict(scope="synthetic_coreml_provider_assignment", size=size,
                  requested_compute_units=compute_units, status="needs_setup",
                  assigned_providers=[], gpu_execution_verified=False,
                  generation_ready=False, animation_model_inference_measured=False)
    try:
        import numpy as np
        import onnxruntime as ort
    except ImportError:
        return report
    if "CoreMLExecutionProvider" not in ort.get_available_providers():
        return report
    try:
        with tempfile.TemporaryDirectory(prefix="zoe-coreml-") as directory:
            options = ort.SessionOptions()
            options.intra_op_num_threads = 4
            options.enable_profiling = True
            options.profile_file_prefix = str(Path(directory) / "profile")
            session = ort.InferenceSession(_graph(size), sess_options=options,
                providers=[("CoreMLExecutionProvider", {"MLComputeUnits": compute_units,
                           "ModelFormat": "NeuralNetwork"}), "CPUExecutionProvider"])
            try:
                data = np.ones((size,size), dtype=np.float32)
                output = session.run(["C"], {"A": data, "B": data})[0]
            finally:
                profile = Path(session.end_profiling())
            if profile.parent.resolve() != Path(directory).resolve() or profile.stat().st_size > 1024**2:
                raise ValueError("Unexpected profiling output")
            events = json.loads(profile.read_text())
            assigned = sorted({event.get("args", {}).get("provider") for event in events
                               if event.get("cat") == "Node" and
                               isinstance(event.get("args", {}).get("provider"), str)})
            if output.shape != (size,size) or output.dtype != np.float32 or not np.all(output == size):
                raise ValueError("Numerical check failed")
            report["assigned_providers"] = assigned
            report["status"] = ("coreml_assignment_observed" if "CoreMLExecutionProvider" in assigned
                               else "cpu_fallback_observed" if assigned == ["CPUExecutionProvider"]
                               else "assignment_unverified")
    except Exception as exc:
        report.update(status="error", reason=str(exc))
    return report


if __name__ == "__main__":
    print(json.dumps([probe(compute_units=unit) for unit in ("CPUOnly", "CPUAndGPU")], indent=2))
