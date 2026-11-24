"""Pure provider admission policy. No network or provider execution.

Provider classifications must come from trusted host configuration, never
from model output or request payloads. External providers are denied in v0.1
until enforceable zero-cost quota accounting is available.
"""
from dataclasses import dataclass
from enum import Enum


class ProviderKind(Enum):
    LOCAL = "local"
    FREE_EXTERNAL = "free_external"
    PAID = "paid"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Admission:
    allowed: bool
    reason: str


def admit_provider(kind: ProviderKind, *, available: bool) -> Admission:
    """Fail closed; availability is supplied by a trusted host probe."""
    if type(available) is not bool:
        return Admission(False, "invalid_availability")
    if kind is not ProviderKind.LOCAL:
        return Admission(False, "external_provider_blocked")
    if not available:
        return Admission(False, "local_provider_unavailable")
    return Admission(True, "local_provider_available")
