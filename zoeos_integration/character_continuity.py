"""Character DNA, appearance Chronicles, and personality-continuity state for ZoeOS.

Renderer-neutral and offline by design. No animation, voice, storage or autonomy
is implied merely by constructing this object. Hosts own durable storage and
trusted event admission; the emitted motion hints are suggestions, not commands.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import re
from typing import Any

SCHEMA = "zoeos.character-continuity.v1"
ZERO = "0" * 64
MAX_EVENTS = 1024
TRAITS = frozenset((
    "curiosity", "playfulness", "expressiveness", "social_initiative",
    "patience", "caution", "movement_energy", "affectionate_expression",
))
STYLE_FIELDS = frozenset((
    "hair_colour", "hairstyle", "hair_length", "makeup", "nails",
    "outfit", "footwear", "hat", "jewellery", "accessories",
    "temporary_contacts", "grooming",
))
DNA_ENROLMENT_FIELDS = frozenset(("barefoot_height_cm", "natural_hair_colour"))
MOD_TYPES = frozenset(("tattoo", "piercing", "body_modification"))
IDENTIFIER = re.compile(r"^[a-z][a-z0-9_-]{0,47}$")


class ContinuityError(ValueError):
    """Invalid operation, journal evidence, or attempt to rewrite identity."""


def _canonical(value: Any) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def _short_text(value: Any, name: str, maximum: int = 120) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise ContinuityError(name + "_invalid")
    return value.strip()


def _bounded_number(value: Any, name: str, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ContinuityError(name + "_invalid")
    value = float(value)
    if not math.isfinite(value) or not low <= value <= high:
        raise ContinuityError(name + "_invalid")
    return value


def _only(data: dict, keys: frozenset[str]) -> None:
    if not isinstance(data, dict) or set(data) != set(keys):
        raise ContinuityError("event_fields_invalid")


def _initial_state() -> dict:
    return {
        "dna": {
            "identity_id": "zoe-canonical-adult-v1",
            "adult_identity": True,
            "natural_eye_colour": "violet",
            "barefoot_height_cm": None,  # Await genuine owner-confirmed rig measurement.
            "natural_hair_colour": None,  # Dyed pastel pink is NOT assumed natural.
            "face_geometry": "canonical-character-manifest-v1",
            "body_proportions": "canonical-owner-approved-rig",
        },
        "appearance": {
            "hair_colour": "pastel pink / lilac",
            "hairstyle": "long wavy",
            "outfit": "deep-purple sweater and black lower garment",
            "hat": "captain hat",
        },
        "modifications": {},
        "personality": {
            "curiosity": 0.72,
            "playfulness": 0.70,
            "expressiveness": 0.67,
            "social_initiative": 0.55,
            "patience": 0.65,
            "caution": 0.55,
            "movement_energy": 0.62,
            "affectionate_expression": 0.70,
        },
        "experienced_evidence_ids": [],
    }


class CharacterContinuity:
    """An event-replayed character state with hard DNA locks and bounded learning."""

    def __init__(self) -> None:
        self._state = _initial_state()
        self._events: list[dict] = []
        self._head = ZERO

    @property
    def state(self) -> dict:
        return copy.deepcopy(self._state)

    @property
    def chronicles(self) -> list[dict]:
        return copy.deepcopy(self._events)

    @property
    def head(self) -> str:
        return self._head

    def apply(
        self, kind: str, payload: dict, *,
        owner_approved: bool = False, source: str = "trusted_host",
    ) -> dict:
        """Validate first; only then atomically append the new event and state.

        DNA confirmation is one-time enrolment of *unknown* facts, never mutation.
        Body modification and removal require explicit owner approval. Personality
        experiences change learned tendencies at <=0.02 per verified input and
        never change the DNA, face, rig dimensions or natural traits.
        """
        if len(self._events) >= MAX_EVENTS:
            raise ContinuityError("chronicles_capacity_reached")
        if not isinstance(owner_approved, bool):
            raise ContinuityError("owner_approval_invalid")
        source = _short_text(source, "source", 64)
        if not isinstance(payload, dict):
            raise ContinuityError("payload_invalid")
        payload = copy.deepcopy(payload)
        next_state = copy.deepcopy(self._state)

        if kind == "dna.confirm":
            _only(payload, frozenset(("field", "value")))
            if not owner_approved:
                raise ContinuityError("dna_enrolment_requires_owner_approval")
            field = payload["field"]
            if not isinstance(field, str) or field not in DNA_ENROLMENT_FIELDS:
                raise ContinuityError("dna_is_immutable")
            if next_state["dna"][field] is not None:
                raise ContinuityError("dna_already_confirmed")
            if field == "barefoot_height_cm":
                payload["value"] = _bounded_number(
                    payload["value"], field, 100, 250
                )
            else:
                payload["value"] = _short_text(payload["value"], field, 80)
            next_state["dna"][field] = payload["value"]

        elif kind == "appearance.set":
            _only(payload, frozenset(("field", "value")))
            field = payload["field"]
            if not isinstance(field, str) or field not in STYLE_FIELDS:
                raise ContinuityError("cannot_style_identity_field")
            payload["value"] = _short_text(payload["value"], field, 120)
            next_state["appearance"][field] = payload["value"]

        elif kind == "modification.add":
            _only(payload, frozenset(("id", "kind", "location", "description")))
            if not owner_approved:
                raise ContinuityError("modification_requires_owner_approval")
            key = payload["id"]
            if not isinstance(key, str) or not IDENTIFIER.fullmatch(key):
                raise ContinuityError("modification_id_invalid")
            if not isinstance(payload["kind"], str) or payload["kind"] not in MOD_TYPES:
                raise ContinuityError("modification_kind_invalid")
            if key in next_state["modifications"]:
                raise ContinuityError("modification_id_already_used")
            for name in ("location", "description"):
                payload[name] = _short_text(payload[name], name)
            next_state["modifications"][key] = {
                "kind": payload["kind"],
                "location": payload["location"],
                "description": payload["description"],
                "status": "present",
                "removal_trace": None,
            }

        elif kind == "modification.remove":
            _only(payload, frozenset(("id", "removal_trace")))
            if not owner_approved:
                raise ContinuityError("modification_requires_owner_approval")
            key = payload["id"]
            if not isinstance(key, str):
                raise ContinuityError("modification_id_invalid")
            item = next_state["modifications"].get(key)
            if item is None or item["status"] != "present":
                raise ContinuityError("modification_not_present")
            if payload["removal_trace"] is not None:
                payload["removal_trace"] = _short_text(
                    payload["removal_trace"], "removal_trace"
                )
            item["status"] = "removed"
            # A scar is possible, not automatic. The historical entry is retained.
            item["removal_trace"] = payload["removal_trace"]

        elif kind == "personality.experience":
            _only(payload, frozenset(("evidence_id", "trait", "signal")))
            evidence = _short_text(payload["evidence_id"], "evidence_id", 96)
            if evidence in next_state["experienced_evidence_ids"]:
                raise ContinuityError("evidence_replayed")
            trait = payload["trait"]
            if not isinstance(trait, str) or trait not in TRAITS:
                raise ContinuityError("trait_invalid")
            signal = _bounded_number(payload["signal"], "signal", -1, 1)
            current = next_state["personality"][trait]
            next_state["personality"][trait] = round(
                min(1.0, max(0.0, current + signal * 0.02)), 4
            )
            next_state["experienced_evidence_ids"].append(evidence)

        else:
            raise ContinuityError("event_kind_invalid")

        event = {
            "sequence": len(self._events) + 1,
            "kind": kind,
            "payload": payload,
            "owner_approved": owner_approved,
            "source": source,
            "previous_hash": self._head,
        }
        event["hash"] = hashlib.sha256(_canonical(event)).hexdigest()
        self._state = next_state
        self._head = event["hash"]
        self._events.append(event)
        return copy.deepcopy(event)

    def semantic_motion_hints(
        self, *, energy: float = 0.5, stress: float = 0.0,
        reduced_motion: bool = False,
    ) -> dict:
        """Give existing ZoeGaitPose/voice/gesture controllers stable hints.

        This never directly moves Zoe or invents perceived events. The host must
        respect accessibility, explicit user intent and current UI conditions.
        """
        energy = _bounded_number(energy, "energy", 0, 1)
        stress = _bounded_number(stress, "stress", 0, 1)
        if not isinstance(reduced_motion, bool):
            raise ContinuityError("reduced_motion_invalid")
        p = self._state["personality"]
        if reduced_motion:
            gait = "stroll"
        elif energy > 0.70 and p["playfulness"] > 0.71:
            gait = "skip"
        elif energy > 0.75 and p["movement_energy"] > 0.65:
            gait = "brisk"
        elif energy < 0.30 or stress > 0.85:
            gait = "stroll"
        else:
            gait = "walk"
        fidget_weights = {
            "hair_tuck": round(0.25 + 0.55 * p["curiosity"], 3),
            "hat_straighten": round(0.20 + 0.55 * p["expressiveness"], 3),
            "pendant_touch": round(
                0.20 + 0.55 * p["affectionate_expression"], 3
            ),
            "weight_shift": round(0.35 + 0.55 * p["movement_energy"], 3),
            "boot_tap": round(0.15 + 0.60 * p["playfulness"], 3),
        }
        return {
            "preferred_gait": gait,
            "stance_style": (
                "relaxed_asymmetric" if p["movement_energy"] >= 0.55
                else "grounded_calm"
            ),
            "gaze_curiosity": p["curiosity"],
            "signature_fidget_weights": fidget_weights,
            "speech_tone_hints": {
                "warmth": p["affectionate_expression"],
                "spontaneity": p["playfulness"],
                "verbosity_preference": p["expressiveness"],
            },
            "pace_bias": round(max(0.65, min(1.35,
                0.83 + 0.28 * p["movement_energy"] + 0.12 * energy - 0.10 * stress
            )), 3),
            "gesture_expressiveness": round(
                0.5 * p["expressiveness"] + 0.5 * p["playfulness"], 3
            ),
            "idle_curiosity": p["curiosity"],
            "social_initiative": p["social_initiative"],
            "reduced_motion": reduced_motion,
            "identity_id": self._state["dna"]["identity_id"],
        }

    def export(self) -> dict:
        return {
            "schema": SCHEMA,
            "state": self.state,
            "events": self.chronicles,
            "head": self._head,
        }

    @classmethod
    def from_export(cls, document: dict) -> "CharacterContinuity":
        if not isinstance(document, dict) or set(document) != {
            "schema", "state", "events", "head"
        } or document["schema"] != SCHEMA:
            raise ContinuityError("chronicles_schema_invalid")
        if not isinstance(document["events"], list) or len(document["events"]) > MAX_EVENTS:
            raise ContinuityError("chronicles_events_invalid")
        rebuilt = cls()
        for given in document["events"]:
            if not isinstance(given, dict) or set(given) != {
                "sequence", "kind", "payload", "owner_approved", "source",
                "previous_hash", "hash",
            }:
                raise ContinuityError("chronicles_event_invalid")
            if given["previous_hash"] != rebuilt.head:
                raise ContinuityError("chronicles_chain_broken")
            produced = rebuilt.apply(
                given["kind"], given["payload"],
                owner_approved=given["owner_approved"], source=given["source"],
            )
            if produced != given:
                raise ContinuityError("chronicles_event_tampered")
        if rebuilt.head != document["head"] or rebuilt.state != document["state"]:
            raise ContinuityError("chronicles_state_mismatch")
        return rebuilt
