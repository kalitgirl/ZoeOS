from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class UpstreamSpec:
    adapter_id: str
    name: str
    repo_url: str
    install_mode: str
    redistribution: str
    local_personal_enabled: bool = True
    recommended_version: str | None = None
    recommended_model_family: str | None = None
    dependency_constraints: tuple[str, ...] = ()
    uk_personal_use_compatible: bool = True
    requires_territory_confirmation: bool = False
    territory_summary: str = ""
    licence_recheck_triggers: tuple[str, ...] = ()
    notes: str = ""


ZOEANIMATION_ROOT = Path(__file__).resolve().parents[1] / "Zoeanimation"
UPSTREAM_CONFIG_PATH = ZOEANIMATION_ROOT / "config" / "upstreams.json"


def _load_policy() -> tuple[tuple[str, ...], dict[str, UpstreamSpec], dict[str, str]]:
    """Load volatile animation compatibility policy from the isolated module folder."""
    raw = json.loads(UPSTREAM_CONFIG_PATH.read_text(encoding="utf-8"))
    if raw.get("schema_version") not in {1, 2}:
        raise RuntimeError("Unsupported Zoeanimation upstream registry schema")

    triggers = tuple(str(item) for item in raw.get("licence_recheck_triggers", []))
    upstreams: dict[str, UpstreamSpec] = {}

    for adapter_id, item in raw.get("upstreams", {}).items():
        upstreams[adapter_id] = UpstreamSpec(
            adapter_id=adapter_id,
            name=str(item["name"]),
            repo_url=str(item["repo_url"]),
            install_mode=str(item["install_mode"]),
            redistribution=str(item["redistribution"]),
            local_personal_enabled=bool(item.get("local_personal_enabled", True)),
            recommended_version=item.get("recommended_version"),
            recommended_model_family=item.get("recommended_model_family"),
            dependency_constraints=tuple(str(value) for value in item.get("dependency_constraints", [])),
            uk_personal_use_compatible=bool(item.get("uk_personal_use_compatible", True)),
            requires_territory_confirmation=bool(item.get("requires_territory_confirmation", False)),
            territory_summary=str(item.get("territory_summary", "")),
            licence_recheck_triggers=tuple(str(value) for value in item.get("licence_recheck_triggers", [])),
            notes=str(item.get("notes", "")),
        )

    excluded = {str(key): str(value) for key, value in raw.get("excluded_adapters", {}).items()}
    return triggers, upstreams, excluded


FUTURE_LICENCE_RECHECK_TRIGGERS, UPSTREAMS, EXCLUDED_ADAPTERS = _load_policy()
