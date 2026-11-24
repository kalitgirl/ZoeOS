"""Shared admission interface for host-registered engines.

This is a policy helper, not a sandbox. Every engine dispatcher must call it
before execution. Registration must be controlled by trusted host code.
"""
from dataclasses import dataclass
from .free_runtime_policy import Admission, ProviderKind, admit_provider

SUBSYSTEMS = frozenset({
    "cognitive", "speech", "voice", "image", "video", "music",
    "forge", "rigging", "animation", "coding", "research", "evolution",
})


@dataclass(frozen=True)
class EngineProfile:
    subsystem: str
    provider_kind: ProviderKind
    available: bool


def admit_engine(profile: EngineProfile) -> Admission:
    if not isinstance(profile, EngineProfile):
        return Admission(False, "invalid_engine_profile")
    if not isinstance(profile.subsystem, str) or profile.subsystem not in SUBSYSTEMS:
        return Admission(False, "unknown_subsystem")
    return admit_provider(profile.provider_kind, available=profile.available)
