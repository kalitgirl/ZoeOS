"""Preparation-only LTX-2 adapter. No upstream imports or downloads."""
from dataclasses import dataclass

from zoe_animation.upstream import UPSTREAMS


@dataclass(frozen=True)
class LTX2AdapterStatus:
    upstream_url: str
    version: str
    licence_enabled: bool
    execution_ready: bool = False
    reason: str = "LTX-2 execution is not implemented or authorised"


def status() -> LTX2AdapterStatus:
    spec = UPSTREAMS["ltx2"]
    return LTX2AdapterStatus(
        upstream_url=spec.repo_url,
        version=spec.recommended_version,
        licence_enabled=bool(spec.local_personal_enabled and spec.uk_personal_use_compatible),
    )


def generate(*args, **kwargs):
    """Fail closed until licence review and runtime implementation are complete."""
    raise RuntimeError(status().reason)
