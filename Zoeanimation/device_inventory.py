"""Opt-in, device-bound observations; not model validation or dispatch authority."""
from dataclasses import replace
from pathlib import Path
from time import monotonic_ns
from uuid import UUID

from .host_inventory import inspect_local_inventory
from .precision_probe import probe_precision
from .runtime_selection import RuntimeSelection


def _device_uuid(torch, selection):
    if selection.backend not in ('cuda', 'rocm'):
        return None
    try:
        props = torch.cuda.get_device_properties(selection.device_index)
        value = str(props.uuid).removeprefix('GPU-')
        result = UUID(value)
        return str(result) if result.int else None
    except (AttributeError, ValueError, RuntimeError, TypeError):
        return None


def _mps_bytes(torch, name):
    try:
        value = getattr(torch.mps, name)()
        return value if type(value) is int and value >= 0 else None
    except (AttributeError, RuntimeError, TypeError):
        return None


def inspect_device(storage_root: Path, selection: RuntimeSelection, *, confirm=False):
    """Observe one runtime, check device identity around precision and resource probes."""
    if not isinstance(selection, RuntimeSelection) or type(confirm) is not bool:
        raise ValueError('Explicit runtime selection and boolean consent required')
    index = selection.device_index if selection.device_index is not None else 0
    host = inspect_local_inventory(storage_root, backend=selection.backend, device_index=index)
    report = {'scope': 'device_bound_diagnostic', 'selection': selection, 'host': host,
              'status': 'not_tested', 'device_uuid': None, 'torch_version': None,
              'precision_results': None, 'metal_memory': None,
              'observed_monotonic_ns': None, 'generation_ready': False,
              'physical_resources_reserved': False}
    if not confirm:
        return report
    try:
        import torch
    except ImportError:
        report['status'] = 'runtime_unavailable'
        return report
    before = _device_uuid(torch, selection)
    precision = probe_precision(selection.backend, device_index=index, confirm=True)
    host = inspect_local_inventory(storage_root, backend=selection.backend,
                                   device_index=index, probe_accelerator=True)
    after = _device_uuid(torch, selection)
    report.update(host=host, precision_results=precision['results'],
                  torch_version=precision['torch_version'], observed_monotonic_ns=monotonic_ns(),
                  status='needs_validation')
    if host.inventory.backend != selection.backend:
        return report
    if selection.backend in ('cuda', 'rocm'):
        if before is None or before != after:
            report['status'] = 'device_identity_unverified'
            return report
        report['device_uuid'] = after
    if selection.backend == 'mps':
        report['metal_memory'] = {
            'recommended_working_set_bytes': _mps_bytes(torch, 'recommended_max_memory'),
            'driver_allocated_bytes': _mps_bytes(torch, 'driver_allocated_memory'),
            'tensor_allocated_bytes': _mps_bytes(torch, 'current_allocated_memory'),
            'free_vram_bytes': None,
            'scope': 'process_observations_not_free_system_memory',
        }
    if (precision['scope'] != 'tiny_tensor_operations_only'
            or precision['backend'] != selection.backend
            or precision['device_index'] != selection.device_index
            or precision['torch_version'] != str(torch.__version__)
            or precision['results'].get(selection.precision) != 'passed'):
        return report
    # Only the requested, tested precision is included; not model support.
    report['host'] = replace(host, inventory=replace(host.inventory,
                             precisions=frozenset({selection.precision})))
    report['status'] = 'selected_precision_diagnostic_passed'
    return report
