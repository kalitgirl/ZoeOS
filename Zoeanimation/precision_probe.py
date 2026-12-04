"""Opt-in tiny tensor diagnostics; not model or kernel compatibility evidence."""
from __future__ import annotations

PRECISIONS = ("fp32", "fp16", "bf16")


def probe_precision(backend: str, *, device_index: int = 0, confirm: bool = False) -> dict:
    if backend not in {"cpu", "cuda", "rocm", "mps"}:
        raise ValueError("Unsupported local backend")
    if type(device_index) is not int or device_index < 0 or type(confirm) is not bool:
        raise ValueError("Invalid probe parameters")
    report = {"backend": backend, "device_index": device_index if backend in {"cuda", "rocm"} else None,
              "scope": "tiny_tensor_operations_only", "torch_version": None,
              "results": {name: "not_tested" for name in PRECISIONS},
              "generation_ready": False}
    if not confirm:
        return report
    try:
        import torch
        report["torch_version"] = str(torch.__version__)
        if backend in {"cuda", "rocm"}:
            actual = "rocm" if getattr(torch.version, "hip", None) else "cuda"
            if actual != backend or not torch.cuda.is_available() or device_index >= torch.cuda.device_count():
                return report
            device = torch.device("cuda", device_index)
        elif backend == "mps":
            if not torch.backends.mps.is_available():
                return report
            device = torch.device("mps")
        else:
            device = torch.device("cpu")
    except Exception:
        return report
    for name, attribute in zip(PRECISIONS, ("float32", "float16", "bfloat16")):
        try:
            dtype = getattr(torch, attribute)
            with torch.inference_mode():
                x = torch.tensor([[1., 2.], [3., 4.]], dtype=dtype, device=device)
                y = (x @ x) + x
                if y.dtype != dtype or y.device != x.device:
                    report["results"][name] = "failed"
                else:
                    values = y.float().cpu().tolist()
                    report["results"][name] = "passed" if values == [[8., 12.], [18., 26.]] else "failed"
        except Exception:
            report["results"][name] = "probe_error"
    return report
