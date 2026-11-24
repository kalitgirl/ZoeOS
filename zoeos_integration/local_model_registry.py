"""Read trusted host model profiles; no downloads or executable discovery."""
import json
from pathlib import Path
from .local_model_selection import LocalModel


def load_model_registry(path):
    source = Path(path).expanduser()
    if source.stat().st_size > 65536:
        raise ValueError("registry too large")
    data = json.loads(source.read_text(encoding="utf-8"))
    if not isinstance(data, list) or len(data) > 128:
        raise ValueError("invalid registry")
    profiles = []
    for item in data:
        if not isinstance(item, dict):
            raise ValueError("invalid profile")
        model = Path(item["path"]).expanduser()
        ram, rank, tasks = item["required_ram_mib"], item["quality_rank"], item["tasks"]
        if not model.is_absolute() or type(ram) is not int or ram <= 0 or type(rank) is not int:
            raise ValueError("invalid model metadata")
        if not isinstance(tasks, list) or not tasks or any(t not in ("conversation", "coding", "reasoning", "summarisation") for t in tasks):
            raise ValueError("invalid tasks")
        profiles.append(LocalModel(model, ram, tuple(tasks), rank))
    return tuple(profiles)
