"""Experimental, host-reviewed component loading. Not connected to generation routing."""
from __future__ import annotations

from dataclasses import dataclass
from importlib import metadata
from pathlib import Path

from .checkpoint_selection import CheckpointSelection
from .external_components import resolve_component_dependencies
from .component_inventory import REQUIRED


@dataclass(frozen=True)
class ComponentReview:
    lock_sha256: str
    diffusers_version: str
    transformers_version: str
    approved_roles: frozenset[str]
    private_uk_use_reviewed: bool
    compatibility_reviewed: bool


def load_reviewed_components(pipeline, primary: CheckpointSelection,
                             external: dict[str, CheckpointSelection], *,
                             review: ComponentReview, dtype,
                             confirm_model_load: bool = False) -> dict:
    """Load explicit named local components on a fresh, caller-owned pipeline.

    Review fields are host-supplied attestations, not legal or technical proof.
    Failure invalidates this pipeline: discard it rather than retrying in place.
    """
    if confirm_model_load is not True:
        raise ValueError("Explicit model loading consent required")
    resolved = resolve_component_dependencies(primary, external)
    if resolved["status"] != "declared_dependencies_resolved":
        raise ValueError("Unresolved component dependencies")
    if (not isinstance(review, ComponentReview)
            or review.lock_sha256 != resolved["lock_sha256"]
            or review.approved_roles != REQUIRED
            or review.private_uk_use_reviewed is not True
            or review.compatibility_reviewed is not True):
        raise ValueError("Exact component lock requires host licence and compatibility review")
    for package, expected in (("diffusers", review.diffusers_version),
                              ("transformers", review.transformers_version)):
        if not expected or metadata.version(package) != expected:
            raise ValueError("Reviewed runtime version mismatch: " + package)
    for row in resolved["components"]:
        if getattr(pipeline, row["name"], None) is not None:
            raise ValueError("Expected a fresh pipeline with no loaded components")
    loaded = []
    for row in resolved["components"]:
        name = row["name"]
        selected = external.get(name, primary)
        source = Path(selected.cache_root).resolve(strict=True) / (
            "models--" + selected.model_id.replace("/", "--")) / "snapshots" / selected.revision
        kwargs = {"names": [name], "pretrained_model_name_or_path": str(source),
                  "subfolder": row["subfolder"], "local_files_only": True}
        if name not in ("scheduler", "tokenizer"):
            kwargs.update(dtype=dtype, use_safetensors=True)
        pipeline.load_components(**kwargs)
        component = getattr(pipeline, name, None)
        if (component is None or type(component).__name__ != row["class_name"]
                or type(component).__module__.split(".")[0] != row["library"]):
            raise RuntimeError("Unexpected loaded component class: " + name)
        loaded.append(name)
    final = resolve_component_dependencies(primary, external)
    if final["status"] != "declared_dependencies_resolved" or final["lock_sha256"] != resolved["lock_sha256"]:
        raise RuntimeError("Component lock changed during loading")
    return {"scope": "reviewed_component_loading", "status": "loaded",
            "lock_sha256": final["lock_sha256"], "loaded_roles": loaded,
            "host_review_matched": True, "licence_verified": False,
            "runtime_file_provenance_verified": False, "quality_verified": False,
            "generation_ready": False}
