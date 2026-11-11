"""Stable compatibility bridge to the isolated animation upstream registry."""

from Zoeanimation.upstream import (
    EXCLUDED_ADAPTERS,
    FUTURE_LICENCE_RECHECK_TRIGGERS,
    UPSTREAM_CONFIG_PATH,
    UPSTREAMS,
    ZOEANIMATION_ROOT,
    UpstreamSpec,
    _load_policy,
)

__all__ = [
    "EXCLUDED_ADAPTERS",
    "FUTURE_LICENCE_RECHECK_TRIGGERS",
    "UPSTREAM_CONFIG_PATH",
    "UPSTREAMS",
    "ZOEANIMATION_ROOT",
    "UpstreamSpec",
]
