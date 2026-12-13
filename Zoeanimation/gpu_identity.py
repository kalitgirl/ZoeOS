"""Bind a reviewed GPU observation to a durable claim and child runtime."""
from dataclasses import dataclass, asdict
from time import monotonic_ns
from uuid import UUID
import json

from .runtime_selection import RuntimeSelection


@dataclass(frozen=True)
class GPUIdentity:
    backend: str
    device_index: int
    device_uuid: str
    torch_version: str

    def __post_init__(self):
        if (self.backend not in ("cuda", "rocm") or type(self.device_index) is not int
                or self.device_index < 0 or not isinstance(self.torch_version, str)
                or not self.torch_version):
            raise ValueError("Invalid GPU identity")
        if not isinstance(self.device_uuid, str):
            raise ValueError("Expected canonical GPU UUID")
        value = UUID(self.device_uuid)
        if not value.int or str(value) != self.device_uuid:
            raise ValueError("Expected canonical GPU UUID")


def identity_from_diagnostic(report, selection, inventory, *, max_age_seconds=60):
    """Check freshness and exact association; this is host-supplied evidence."""
    if not isinstance(selection, RuntimeSelection) or selection.backend not in ("cuda", "rocm"):
        raise ValueError("GPU selection required")
    if (not isinstance(report, dict) or report.get("scope") != "device_bound_diagnostic"
            or report.get("status") != "selected_precision_diagnostic_passed"
            or report.get("selection") != selection
            or getattr(report.get("host"), "inventory", None) != inventory
            or getattr(report.get("host"), "device_index", None) != selection.device_index
            or inventory.backend != selection.backend
            or inventory.precisions != frozenset({selection.precision})):
        raise ValueError("Matching GPU diagnostic required")
    observed = report.get("observed_monotonic_ns")
    if type(observed) is not int or not 0 <= monotonic_ns() - observed <= max_age_seconds * 1_000_000_000:
        raise ValueError("GPU diagnostic expired or invalid")
    return GPUIdentity(selection.backend, selection.device_index, report.get("device_uuid"),
                       report.get("torch_version"))


def identity_record(identity):
    return json.dumps(asdict(identity), sort_keys=True, separators=(",", ":"))


def verify_gpu_identity(torch, selection, identity):
    """Check actual worker-visible UUID, backend, logical index and runtime version."""
    from .device_inventory import _device_uuid
    if (not isinstance(identity, GPUIdentity) or identity.backend != selection.backend
            or identity.device_index != selection.device_index
            or str(torch.__version__) != identity.torch_version
            or ("rocm" if getattr(torch.version, "hip", None) else "cuda") != identity.backend
            or not torch.cuda.is_available() or torch.cuda.current_device() != identity.device_index
            or _device_uuid(torch, selection) != identity.device_uuid):
        raise RuntimeError("Worker GPU identity or runtime changed")
