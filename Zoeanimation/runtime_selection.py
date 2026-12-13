"""Exact opt-in runtime settings; no fallback or model compatibility claim."""
from dataclasses import dataclass


@dataclass(frozen=True)
class RuntimeSelection:
    backend: str
    precision: str
    device_index: int | None = None

    def __post_init__(self):
        supported = {"cpu": {"fp32"}, "cuda": {"fp32", "fp16", "bf16"},
                     "rocm": {"fp32", "fp16", "bf16"}, "mps": {"fp32", "fp16"}}
        if self.backend not in supported or self.precision not in supported[self.backend]:
            raise ValueError("Unsupported explicit backend or precision")
        if self.backend in ("cuda", "rocm"):
            if type(self.device_index) is not int or self.device_index < 0:
                raise ValueError("Explicit logical GPU index required")
        elif self.device_index is not None:
            raise ValueError("CPU/Metal selection cannot specify a GPU index")

    @property
    def torch_device(self):
        return "cuda" if self.backend == "rocm" else self.backend


def select_runtime(torch, selection: RuntimeSelection, *, bind_device=False):
    """Verify backend and precision. Bind a CUDA device only in the isolated child."""
    if not isinstance(selection, RuntimeSelection) or type(bind_device) is not bool:
        raise ValueError("Explicit runtime selection required")
    if selection.backend in ("cuda", "rocm"):
        observed = "rocm" if getattr(torch.version, "hip", None) else "cuda"
        if (observed != selection.backend or not torch.cuda.is_available()
                or selection.device_index >= torch.cuda.device_count()):
            raise RuntimeError("Selected accelerator unavailable or backend mismatch")
        if bind_device:
            torch.cuda.set_device(selection.device_index)
        if torch.cuda.current_device() != selection.device_index:
            raise RuntimeError("Selected accelerator device mismatch")
        if selection.precision == "bf16" and not torch.cuda.is_bf16_supported():
            raise RuntimeError("Selected BF16 precision unavailable")
    elif selection.backend == "mps" and not torch.backends.mps.is_available():
        raise RuntimeError("Selected Metal backend unavailable")
    return getattr(torch, {"fp32": "float32", "fp16": "float16", "bf16": "bfloat16"}[selection.precision])
