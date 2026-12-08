"""Optional worker-local samples at stage boundaries, not utilisation estimates."""
from time import process_time_ns

from .execution_telemetry import _current_rss_bytes

FIELDS = ('rss_bytes', 'cpu_time_ns', 'torch_allocated_bytes')
SCOPE = 'worker_stage_boundary'


def _count(value):
    return value if type(value) is int and 0 <= value < 2**63 else None


def sample_resources(torch=None, *, backend='cpu', device_index=None):
    allocated = None
    try:
        if backend == 'cuda' and device_index is not None and torch.cuda.current_device() == device_index:
            allocated = torch.cuda.memory_allocated(device_index)
        elif backend == 'mps':
            allocated = torch.mps.current_allocated_memory()
    except Exception:
        pass
    return {'scope': SCOPE, 'rss_bytes': _count(_current_rss_bytes()),
            'cpu_time_ns': _count(process_time_ns()), 'torch_allocated_bytes': _count(allocated)}


def validated_sample(value):
    if not isinstance(value, dict) or value.get('scope') != SCOPE:
        return None
    if set(value) != {'scope', *FIELDS}:
        return None
    if any(value[k] is not None and _count(value[k]) is None for k in FIELDS):
        return None
    return dict(value)
