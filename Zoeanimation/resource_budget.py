"""Advisory resource checks for an exact local animation configuration.

No model is loaded, no settings are changed, and no licence is approved.
Budgets must come from model-specific evidence, not generic VRAM tiers.
"""
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Configuration:
    adapter: str
    model_revision: str
    backend: str
    precision: str
    width: int
    height: int
    frames: int
    offload: str
    quantization: str = "none"


@dataclass(frozen=True)
class Budget:
    configuration: Configuration
    evidence: str
    vram_bytes: int
    ram_bytes: int
    missing_weights_bytes: int
    working_bytes: int


@dataclass(frozen=True)
class Inventory:
    backend: str | None
    precisions: frozenset[str] | None
    free_vram_bytes: int | None
    free_ram_bytes: int | None
    free_storage_bytes: int | None


def _byte_count(value):
    return type(value) is int and value >= 0


def inspect_resources(request: Configuration, budget: Budget | None,
                      inventory: Inventory) -> dict:
    blocked, unknown = [], []
    if any(not isinstance(value, str) or not value.strip() for value in
           (request.adapter, request.model_revision, request.backend,
            request.precision, request.offload, request.quantization)):
        blocked.append("invalid_configuration")
    if any(type(value) is not int or value <= 0 for value in
           (request.width, request.height, request.frames)):
        blocked.append("invalid_dimensions_or_frames")
    if budget is None:
        unknown.append("model_specific_budget_missing")
    elif budget.configuration != request:
        unknown.append("budget_configuration_mismatch")
    elif (not isinstance(budget.evidence, str) or not budget.evidence.strip()
          or not all(_byte_count(value) for value in
                     (budget.vram_bytes, budget.ram_bytes,
                      budget.missing_weights_bytes, budget.working_bytes))
          or budget.ram_bytes == 0 or budget.working_bytes == 0
          or (request.backend in {"cuda", "rocm"} and budget.vram_bytes == 0)):
        blocked.append("invalid_budget")
    else:
        for label, available, required in (
            ("vram", inventory.free_vram_bytes, budget.vram_bytes),
            ("ram", inventory.free_ram_bytes, budget.ram_bytes),
            ("storage", inventory.free_storage_bytes,
             budget.missing_weights_bytes + budget.working_bytes),
        ):
            if required == 0:
                continue
            if available is None:
                unknown.append(label + "_unknown")
            elif not _byte_count(available):
                blocked.append(label + "_invalid")
            elif available < required:
                blocked.append(label + "_insufficient")
    if inventory.backend is None:
        unknown.append("backend_unknown")
    elif inventory.backend != request.backend:
        blocked.append("backend_incompatible")
    if inventory.precisions is None:
        unknown.append("precision_unknown")
    elif (not isinstance(inventory.precisions, frozenset)
          or any(not isinstance(p, str) for p in inventory.precisions)):
        blocked.append("precision_inventory_invalid")
    elif request.precision not in inventory.precisions:
        blocked.append("precision_unsupported")
    status = "blocked" if blocked else "needs_validation" if unknown else "passed"
    return {
        "scope": "supplied_resource_budget_only",
        "status": status,
        "resource_checks_passed": status == "passed",
        "blocked": blocked,
        "unknown": unknown,
        "generation_ready": False,
        "state_modified": False,
    }


def propose_configurations(request: Configuration, budgets: tuple[Budget, ...],
                           inventory: Inventory, *, performance_report: dict | None = None) -> dict:
    """Return advisory alternatives, never apply a change or launch generation.

    Only exact budgets for the requested adapter, model revision and backend
    are eligible. Precision, quantization, resolution, frames and offload
    changes require approval even if they happen to preserve visual quality.
    Input order is retained; no unmeasured quality ranking is invented.
    """
    by_config = {}
    for budget in budgets:
        if budget.configuration in by_config:
            raise ValueError("Ambiguous duplicate resource budget")
        by_config[budget.configuration] = budget

    original = inspect_resources(request, by_config.get(request), inventory)
    alternatives = []
    if original["status"] != "passed" and not any(
        reason in original["blocked"]
        for reason in ("invalid_configuration", "invalid_dimensions_or_frames")
    ):
        for configuration, budget in by_config.items():
            if configuration == request or (
                configuration.adapter, configuration.model_revision, configuration.backend
            ) != (request.adapter, request.model_revision, request.backend):
                continue
            result = inspect_resources(configuration, budget, inventory)
            if result["status"] != "passed":
                continue
            fields = ("precision", "quantization", "width", "height", "frames", "offload")
            changes = {
                name: {"requested": getattr(request, name),
                       "proposed": getattr(configuration, name)}
                for name in fields
                if getattr(request, name) != getattr(configuration, name)
            }
            alternatives.append({
                "configuration": asdict(configuration),
                "changes": changes,
                "approval_required": True,
                "resource_checks_passed": True,
            })
    proposal = {
        "scope": "advisory_configuration_proposals",
        "requested": asdict(request),
        "requested_report": original,
        "status": ("requested_budget_passed" if original["status"] == "passed"
                   else "approval_required" if alternatives else original["status"]),
        "alternatives": alternatives,
        "applied_configuration": None,
        "generation_ready": False,
        "state_modified": False,
    }

    if performance_report is not None:
        if (performance_report.get("scope") != "synthetic_square_matmul"
                or performance_report.get("backend") != request.backend):
            raise ValueError("Benchmark scope or backend mismatch")
        rows = performance_report["results"]
        proposal["performance_report"] = performance_report
        original["precision_benchmark"] = rows.get(request.precision)
        for choice in alternatives:
            choice["precision_benchmark"] = rows.get(choice["configuration"]["precision"])
    return proposal
