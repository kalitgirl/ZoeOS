"""Offline hardware and explicitly provisioned model discovery."""
import os
import platform
import shutil
from pathlib import Path


def hardware_profile():
    return {
        "system": platform.system(),
        "architecture": platform.machine(),
        "logical_cpus": os.cpu_count(),
        "apple_silicon": platform.system() == "Darwin"
        and platform.machine().lower() in {"arm64", "aarch64"},
        "gpu_verified": False,
    }


def inspect_local_model(model_path, executable):
    """Check presence only; never download, launch or claim inference readiness."""
    model = Path(model_path).expanduser() if model_path else None
    model_present = bool(model and model.is_file() and model.stat().st_size > 0)
    executable_present = bool(executable and shutil.which(executable))
    return {
        "model_present": model_present,
        "executable_present": executable_present,
        "prerequisites_present": model_present and executable_present,
        "inference_verified": False,
        "network_used": False,
    }
