"""Transport explicit reviewed component selections across the worker boundary."""
from dataclasses import asdict
from .checkpoint_selection import CheckpointSelection
from .component_inventory import REQUIRED
from .reviewed_component_loader import ComponentReview


def encode_reviewed_job(checkpoint, external, review):
    if external is None and review is None:
        return None
    if (not isinstance(checkpoint, CheckpointSelection)
            or not isinstance(external, dict) or set(external) - REQUIRED
            or any(not isinstance(v, CheckpointSelection) for v in external.values())
            or not isinstance(review, ComponentReview)
            or not isinstance(review.approved_roles, frozenset)
            or review.approved_roles != REQUIRED
            or review.private_uk_use_reviewed is not True
            or review.compatibility_reviewed is not True):
        raise ValueError("Explicit reviewed component job required")
    data = asdict(review)
    data["approved_roles"] = sorted(review.approved_roles)
    return {"external": {k: asdict(v) for k, v in external.items()}, "review": data}


def decode_reviewed_job(checkpoint, payload):
    if payload is None:
        return None, None
    if not isinstance(payload, dict) or set(payload) != {"external", "review"}:
        raise ValueError("Invalid reviewed job payload")
    if not isinstance(payload["external"], dict) or not isinstance(payload["review"], dict):
        raise ValueError("Invalid reviewed job fields")
    data = dict(payload["review"])
    roles = data.get("approved_roles")
    if not isinstance(roles, list) or any(not isinstance(v, str) for v in roles) or len(roles) != len(REQUIRED):
        raise ValueError("Invalid approved roles")
    data["approved_roles"] = frozenset(roles)
    external = {k: CheckpointSelection(**v) for k, v in payload["external"].items()}
    review = ComponentReview(**data)
    encode_reviewed_job(checkpoint, external, review)
    return external, review
