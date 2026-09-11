from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from .errors import CodingSchemaError
from .policy import CodingRuntimePolicy


PROMPT_TO_SPEC_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "additionalProperties": False,
    "required": ["title", "goal", "acceptance_criteria", "constraints", "out_of_scope"],
    "properties": {
        "title": {"type": "string", "minLength": 1, "maxLength": 160},
        "goal": {"type": "string", "minLength": 1, "maxLength": 4000},
        "acceptance_criteria": {"type": "array", "maxItems": 12, "items": {"type": "string", "maxLength": 500}},
        "constraints": {"type": "array", "maxItems": 12, "items": {"type": "string", "maxLength": 500}},
        "out_of_scope": {"type": "array", "maxItems": 12, "items": {"type": "string", "maxLength": 500}},
    },
}

CHANGE_PLAN_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "additionalProperties": False,
    "required": ["summary", "files", "test_ids"],
    "properties": {
        "summary": {"type": "string", "minLength": 1, "maxLength": 2000},
        "files": {
            "type": "array", "minItems": 1, "maxItems": 12,
            "items": {
                "type": "object", "additionalProperties": False,
                "required": ["path", "operation", "reason"],
                "properties": {
                    "path": {"type": "string", "minLength": 1, "maxLength": 240},
                    "operation": {"enum": ["create", "update"]},
                    "reason": {"type": "string", "minLength": 1, "maxLength": 500},
                },
            },
        },
        "test_ids": {"type": "array", "maxItems": 12, "items": {"type": "string", "maxLength": 80}},
    },
}

IMPLEMENTATION_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "additionalProperties": False,
    "required": ["summary", "edits"],
    "properties": {
        "summary": {"type": "string", "minLength": 1, "maxLength": 2000},
        "edits": {
            "type": "array", "minItems": 1, "maxItems": 12,
            "items": {
                "type": "object", "additionalProperties": False,
                "required": ["path", "operation", "base_sha256", "content"],
                "properties": {
                    "path": {"type": "string", "minLength": 1, "maxLength": 240},
                    "operation": {"enum": ["create", "update"]},
                    "base_sha256": {"type": ["string", "null"], "pattern": "^[0-9a-f]{64}$"},
                    "content": {"type": "string"},
                },
            },
        },
    },
}


def _object(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise CodingSchemaError(label + "_must_be_object")
    return value


def _exact_keys(value: Mapping[str, Any], required: set[str], label: str) -> None:
    missing = sorted(required - set(value))
    unknown = sorted(set(value) - required)
    if missing:
        raise CodingSchemaError(label + "_missing_keys:" + ",".join(missing))
    if unknown:
        raise CodingSchemaError(label + "_unknown_keys:" + ",".join(unknown))


def _text(value: Any, label: str, maximum: int, *, allow_empty: bool = False) -> str:
    if not isinstance(value, str):
        raise CodingSchemaError(label + "_must_be_string")
    if not allow_empty and not value.strip():
        raise CodingSchemaError(label + "_must_not_be_empty")
    if len(value) > maximum:
        raise CodingSchemaError(label + "_too_long")
    if any(
        (ord(char) < 32 and char not in "\t\r\n")
        or ord(char) == 127
        or 0x202A <= ord(char) <= 0x202E
        or 0x2066 <= ord(char) <= 0x2069
        for char in value
    ):
        raise CodingSchemaError(label + "_contains_unsafe_control")
    return value


def _text_list(value: Any, label: str, maximum_items: int, maximum_chars: int) -> list[str]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise CodingSchemaError(label + "_must_be_array")
    if len(value) > maximum_items:
        raise CodingSchemaError(label + "_too_many_items")
    return [_text(item, label + "_item", maximum_chars) for item in value]


def validate_spec(raw: Any, policy: CodingRuntimePolicy) -> dict[str, Any]:
    value = _object(raw, "spec")
    keys = {"title", "goal", "acceptance_criteria", "constraints", "out_of_scope"}
    _exact_keys(value, keys, "spec")
    return {
        "title": _text(value["title"], "spec_title", 160),
        "goal": _text(value["goal"], "spec_goal", 4000),
        "acceptance_criteria": _text_list(value["acceptance_criteria"], "acceptance_criteria", policy.max_acceptance_criteria, 500),
        "constraints": _text_list(value["constraints"], "constraints", policy.max_constraints, 500),
        "out_of_scope": _text_list(value["out_of_scope"], "out_of_scope", policy.max_constraints, 500),
    }


def validate_plan_shape(raw: Any, policy: CodingRuntimePolicy) -> dict[str, Any]:
    value = _object(raw, "plan")
    _exact_keys(value, {"summary", "files", "test_ids"}, "plan")
    files = value["files"]
    if isinstance(files, (str, bytes)) or not isinstance(files, Sequence):
        raise CodingSchemaError("plan_files_must_be_array")
    if not files:
        raise CodingSchemaError("plan_files_must_not_be_empty")
    if len(files) > policy.max_files:
        raise CodingSchemaError("plan_too_many_files")
    normalized_files = []
    for index, raw_file in enumerate(files):
        item = _object(raw_file, "plan_file")
        _exact_keys(item, {"path", "operation", "reason"}, "plan_file")
        operation = item["operation"]
        if operation not in ("create", "update"):
            raise CodingSchemaError("plan_file_invalid_operation")
        normalized_files.append({
            "path": _text(item["path"], "plan_file_path", policy.max_path_chars),
            "operation": operation,
            "reason": _text(item["reason"], "plan_file_reason", 500),
        })
    tests = _text_list(value["test_ids"], "test_ids", policy.max_tests, 80)
    return {"summary": _text(value["summary"], "plan_summary", 2000), "files": normalized_files, "test_ids": tests}


def validate_implementation_shape(raw: Any, policy: CodingRuntimePolicy) -> dict[str, Any]:
    value = _object(raw, "implementation")
    _exact_keys(value, {"summary", "edits"}, "implementation")
    edits = value["edits"]
    if isinstance(edits, (str, bytes)) or not isinstance(edits, Sequence):
        raise CodingSchemaError("implementation_edits_must_be_array")
    if not edits:
        raise CodingSchemaError("implementation_edits_must_not_be_empty")
    if len(edits) > policy.max_files:
        raise CodingSchemaError("implementation_too_many_files")
    normalized_edits = []
    for raw_edit in edits:
        item = _object(raw_edit, "implementation_edit")
        _exact_keys(item, {"path", "operation", "base_sha256", "content"}, "implementation_edit")
        operation = item["operation"]
        if operation not in ("create", "update"):
            raise CodingSchemaError("implementation_invalid_operation")
        base_hash = item["base_sha256"]
        if base_hash is not None and (
            not isinstance(base_hash, str) or len(base_hash) != 64 or any(c not in "0123456789abcdef" for c in base_hash)
        ):
            raise CodingSchemaError("implementation_invalid_base_sha256")
        normalized_edits.append({
            "path": _text(item["path"], "implementation_path", policy.max_path_chars),
            "operation": operation,
            "base_sha256": base_hash,
            "content": _text(item["content"], "implementation_content", policy.max_generated_file_bytes, allow_empty=True),
        })
    return {"summary": _text(value["summary"], "implementation_summary", 2000), "edits": normalized_edits}
