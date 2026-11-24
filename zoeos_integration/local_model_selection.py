"""Select among trusted host-provisioned model profiles without network access."""
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class LocalModel:
    path: Path
    required_ram_mib: int
    tasks: tuple[str, ...]
    quality_rank: int


def select_model(models, *, task: str, available_ram_mib: int):
    """Return an eligible profile or None; RAM estimates are host supplied."""
    if type(available_ram_mib) is not int or available_ram_mib <= 0:
        return None
    if task not in {"conversation", "coding", "reasoning", "summarisation"}:
        return None
    budget = available_ram_mib * 3 // 4
    eligible = []
    for model in models:
        if not isinstance(model, LocalModel):
            continue
        if type(model.required_ram_mib) is not int or not 0 < model.required_ram_mib <= budget:
            continue
        if type(model.quality_rank) is not int or task not in model.tasks:
            continue
        try:
            if model.path.suffix.lower() != ".gguf" or not model.path.is_file() or model.path.stat().st_size <= 0:
                continue
        except OSError:
            continue
        eligible.append(model)
    return min(eligible, key=lambda m: (-m.quality_rank, m.required_ram_mib, str(m.path)), default=None)
