"""Replay transferred safe-step evidence against independently retained pins.

This is snapshot replay, not a live filesystem scan, validation receipt, approval,
or execution boundary. A verified blocked packet remains blocked.
"""
from __future__ import annotations

import json
import math
from typing import Any

from zoeos_integration.project_state_anchor import _authority as _anchor_authority
from zoeos_integration.safe_step_preparation import (
    SafeStepPreparationError,
    _canonical,
    prepare_safe_step,
    recompute_preparation_fingerprint,
)

MAX_TRANSFER_BYTES = 8 * 1024 * 1024
MAX_TRANSFER_NODES = 400_000
MAX_TRANSFER_DEPTH = 32


def _bounded_inputs(packet: Any, previous: Any, current: Any) -> dict[str, Any]:
    """Detach plain JSON inputs with aggregate size, depth and traversal bounds."""
    values = {"packet": packet, "previous": previous, "current": current}
    if any(type(value) is not dict for value in values.values()):
        raise SafeStepPreparationError("verification_inputs_must_be_json_objects")
    nodes = characters = 0
    active: set[int] = set()

    def text(value: str) -> None:
        nonlocal characters
        characters += len(value)
        if characters > MAX_TRANSFER_BYTES:
            raise SafeStepPreparationError("verification_transfer_too_large")

    def visit(value: Any, depth: int) -> None:
        nonlocal nodes
        nodes += 1
        if nodes > MAX_TRANSFER_NODES or depth > MAX_TRANSFER_DEPTH:
            raise SafeStepPreparationError("verification_transfer_structure_limit")
        kind = type(value)
        if kind is str:
            text(value)
        elif kind is int:
            if value.bit_length() > 64:
                raise SafeStepPreparationError("verification_integer_out_of_range")
        elif kind is float:
            if not math.isfinite(value):
                raise SafeStepPreparationError("verification_nonfinite_number")
        elif value is None or kind is bool:
            return
        elif kind in (dict, list):
            if id(value) in active:
                raise SafeStepPreparationError("verification_cyclic_input")
            if len(value) > MAX_TRANSFER_NODES - nodes:
                raise SafeStepPreparationError("verification_transfer_structure_limit")
            active.add(id(value))
            if kind is dict:
                for key, item in value.items():
                    if type(key) is not str:
                        raise SafeStepPreparationError("verification_json_key_invalid")
                    text(key)
                    visit(item, depth + 1)
            else:
                for item in value:
                    visit(item, depth + 1)
            active.remove(id(value))
        else:
            raise SafeStepPreparationError("verification_non_json_value")

    try:
        visit(values, 0)
        # ASCII encoding makes len(chunk) an exact byte count, including escapes.
        # This transport budget does not change the producer's canonical hashing.
        encoder = json.JSONEncoder(sort_keys=True, separators=(",", ":"),
                                   ensure_ascii=True, allow_nan=False)
        chunks: list[str] = []
        size = 0
        for chunk in encoder.iterencode(values):
            size += len(chunk)
            if size > MAX_TRANSFER_BYTES:
                raise SafeStepPreparationError("verification_transfer_too_large")
            chunks.append(chunk)
        return json.loads("".join(chunks))
    except SafeStepPreparationError:
        raise
    except (TypeError, ValueError, RecursionError, RuntimeError) as exc:
        raise SafeStepPreparationError("verification_input_not_stable_json") from exc


def _anchor_boundary(snapshot: dict[str, Any]) -> None:
    """Keep literal inspection-only fields strict at this new consumer boundary."""
    if _canonical(snapshot.get("authority")) != _canonical(_anchor_authority("read_only_inspection")):
        raise SafeStepPreparationError("verification_anchor_authority_invalid")
    if (
        snapshot.get("repository_commit_role") != "external_reference_only"
        or snapshot.get("repository_commit_matches_tree_verified") is not False
        or snapshot.get("repository_head_is_separate_from_stable_release_identity") is not True
        or type(snapshot.get("file_count")) is not int
        or type(snapshot.get("total_bytes")) is not int
        or type(snapshot.get("learning_hook")) is not dict
        or snapshot["learning_hook"].get("persistence_authority") is not False
    ):
        raise SafeStepPreparationError("verification_anchor_inspection_contract_invalid")


def verify_safe_step_preparation(
    packet: dict[str, Any],
    previous_snapshot: dict[str, Any],
    current_snapshot: dict[str, Any],
    *,
    expected_preparation_fingerprint: str,
    expected_previous_fingerprint: str,
    expected_current_fingerprint: str,
) -> dict[str, Any]:
    """Return a detached reconstructed packet only after pinned, exact replay.

    All three pins must be retained through the caller's trusted evidence path,
    not copied from transferred envelopes. Reconstructed fields are compared as
    canonical JSON, so numeric zero cannot stand in for a false authority flag.
    Success proves correspondence to supplied pinned snapshots, not their live
    freshness, test success, receipt validity or permission to perform an action.
    The producer's advisory/blocked status is returned unchanged.
    """
    for name, value in (
        ("preparation", expected_preparation_fingerprint),
        ("previous", expected_previous_fingerprint),
        ("current", expected_current_fingerprint),
    ):
        if type(value) is not str or len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
            raise SafeStepPreparationError(f"verification_{name}_pin_invalid")

    inputs = _bounded_inputs(packet, previous_snapshot, current_snapshot)
    received, previous, current = inputs["packet"], inputs["previous"], inputs["current"]
    _anchor_boundary(previous)
    _anchor_boundary(current)
    actual = recompute_preparation_fingerprint(received)
    if actual != expected_preparation_fingerprint:
        raise SafeStepPreparationError("verification_preparation_pin_mismatch")
    try:
        reconstructed = prepare_safe_step(
            previous, current,
            expected_previous_fingerprint=expected_previous_fingerprint,
            expected_current_fingerprint=expected_current_fingerprint,
        )
    except SafeStepPreparationError:
        raise
    except (KeyError, TypeError, ValueError, RecursionError) as exc:
        raise SafeStepPreparationError("verification_anchor_replay_invalid") from exc
    if _canonical(received) != _canonical(reconstructed):
        raise SafeStepPreparationError("verification_preparation_replay_mismatch")
    return reconstructed
