"""Non-executing, byte-pinned review of external ZoeOS import symbols.

Read-only advisory: these checks establish that a supplied Git blob has a
matching object ID and that its AST declares requested names. They cannot
prove commit-tree membership, package execution, side effects, or CI success.
"""
from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path
import re
from typing import Any, Mapping

from .stable_import_readiness import prepare_pinned_import_readiness

SCHEMA = "zoeos.evolution-external-symbol-review.v1"
VERSION = "0.1.0"
_NAME = re.compile(r"[A-Za-z_][A-Za-z_0-9]*\Z")
_SHA1 = re.compile(r"[0-9a-f]{40}\Z")
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_REPO = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9_.-]{0,99}/[A-Za-z0-9_-][A-Za-z0-9_.-]{0,99}\Z")
_MAX_MODULES = 128
_MAX_SYMBOLS = 256
_MAX_BLOB_BYTES = 1024 * 1024
_MAX_TOTAL_BLOB_BYTES = 8 * 1024 * 1024
_AUTHORITY = {key: False for key in (
    "may_edit_source", "may_execute_commands", "may_approve", "may_self_approve",
    "may_write_learning", "may_commit", "may_push", "may_merge", "may_deploy",
    "may_promote",
)}


class StableExternalSymbolReviewError(ValueError):
    """Input evidence cannot safely support an external symbol review."""


def _fail(reason: str) -> None:
    raise StableExternalSymbolReviewError("external_symbol_review_" + reason)


def git_blob_sha1(raw: bytes) -> str:
    """Hash literal Git blob object bytes; this is NOT commit authentication."""
    if type(raw) is not bytes or len(raw) > _MAX_BLOB_BYTES:
        _fail("blob_type_or_size_invalid")
    return hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\x00" + raw).hexdigest()


def _top_level_declarations(tree: ast.Module) -> tuple[set[str], set[str]]:
    """Find *unconditional syntactic declarations*, never evaluate the AST.

    Imports/re-exports, assignments without values and conditional definitions
    are not treated as verified declarations; they require runtime review.
    """
    defined: set[str] = set()
    reexported: set[str] = set()
    for node in tree.body:
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            defined.add(node.name)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    defined.add(target.id)
        elif isinstance(node, ast.AnnAssign):
            if isinstance(node.target, ast.Name) and node.value is not None:
                defined.add(node.target.id)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                if alias.name != "*":
                    reexported.add(alias.asname or alias.name.split(".")[0])
    return defined, reexported - defined


def review_external_blob_symbols(
    *,
    required_external_symbols: Mapping[str, list[str]],
    supplied_source_bytes: Mapping[str, bytes],
    host_git_blob_sha1: Mapping[str, str],
    repository: str,
    host_observed_commit_sha1: str,
) -> dict[str, Any]:
    """Check content hashes and static declarations of host-provided file bytes.

    The host independently authenticates the repository, commit identity and
    tree membership. A caller-controlled Git hash by itself is not such proof.
    Partial evidence is reported as blocked; invalid or tampered input raises.
    """
    if type(repository) is not str or not _REPO.fullmatch(repository) or any(
        part in {".", ".."} or part.startswith(".") for part in repository.split("/")
    ):
        _fail("repository_invalid")
    if type(host_observed_commit_sha1) is not str or not _SHA1.fullmatch(host_observed_commit_sha1):
        _fail("commit_pin_invalid")
    if (type(required_external_symbols) is not dict or
        type(supplied_source_bytes) is not dict or type(host_git_blob_sha1) is not dict):
        _fail("mapping_type_invalid")
    if not 1 <= len(required_external_symbols) <= _MAX_MODULES:
        _fail("module_count_invalid")
    requested: dict[str, list[str]] = {}
    for module, symbols in required_external_symbols.items():
        if (type(module) is not str or not _NAME.fullmatch(module) or
            type(symbols) is not list or not symbols or len(symbols) > _MAX_SYMBOLS or
            any(type(x) is not str or not _NAME.fullmatch(x) for x in symbols)):
            _fail("external_dependency_shape_invalid")
        if len(set(symbols)) != len(symbols):
            _fail("duplicate_required_symbol")
        requested[module] = sorted(symbols)
    required = set(requested)
    supplied = set(supplied_source_bytes)
    if supplied != set(host_git_blob_sha1) or supplied - required:
        _fail("unexpected_or_unpinned_blob")
    if sum(len(x) if type(x) is bytes else _MAX_TOTAL_BLOB_BYTES + 1
           for x in supplied_source_bytes.values()) > _MAX_TOTAL_BLOB_BYTES:
        _fail("total_blob_bytes_exceeded")

    observations: list[dict[str, Any]] = []
    missing_modules = sorted(required - supplied)
    missing_symbols: dict[str, list[str]] = {}
    unreviewable_symbols: dict[str, list[str]] = {}
    for module in sorted(supplied):
        raw = supplied_source_bytes[module]
        pin = host_git_blob_sha1[module]
        if type(pin) is not str or not _SHA1.fullmatch(pin):
            _fail("blob_pin_invalid")
        actual_git_blob = git_blob_sha1(raw)
        if actual_git_blob != pin:
            _fail("blob_digest_mismatch")
        try:
            tree = ast.parse(raw.decode("utf-8"), filename=f"skills/evolution/{module}.py")
        except (SyntaxError, UnicodeError, ValueError, TypeError, RecursionError) as exc:
            raise StableExternalSymbolReviewError("external_symbol_review_invalid_python_blob") from exc
        definitions, reexports = _top_level_declarations(tree)
        outstanding = set(requested[module]) - definitions
        uncertain = sorted(outstanding & reexports)
        absent = sorted(outstanding - reexports)
        if absent:
            missing_symbols[module] = absent
        if uncertain:
            unreviewable_symbols[module] = uncertain
        # This is a warning inventory only: imports are never resolved or run.
        import_origins: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                import_origins.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                label = "." * node.level + (node.module or "")
                import_origins.add(label)
        observations.append({
            "module": module,
            "repository_path": f"skills/evolution/{module}.py",
            "pinned_git_blob_sha1": pin,
            "source_sha256": hashlib.sha256(raw).hexdigest(),
            "required_symbols": requested[module],
            "statically_declared_symbols": sorted(set(requested[module]) & definitions),
            "missing_declarations": absent,
            "imported_reexports_unverified": uncertain,
            "observed_other_imports_not_resolved": sorted(import_origins),
        })

    blocked = bool(missing_modules or missing_symbols or unreviewable_symbols)
    result: dict[str, Any] = {
        "schema": SCHEMA,
        "component_version": VERSION,
        "state": ("blocked_missing_or_unreviewable_external_symbols" if blocked else
                  "static_external_declarations_found_owner_review_required"),
        "repository": repository,
        "host_observed_commit_sha1": host_observed_commit_sha1,
        "commit_tree_membership": "not_cryptographically_verified_by_this_component",
        "required_module_count": len(requested),
        "observed_module_count": len(observations),
        "missing_external_modules": missing_modules,
        "missing_declarations": {k: missing_symbols[k] for k in sorted(missing_symbols)},
        "imported_reexports_unverified": {k: unreviewable_symbols[k] for k in sorted(unreviewable_symbols)},
        "blob_observations": observations,
        "next_safe_action": ("collect_or_review_missing_external_source_evidence" if blocked else
                             "isolated_runtime_imports_then_application_and_xcode_validation"),
        "learning_review_hook": {
            "status": "proposed_unreviewed_only", "memory_write_permitted": False,
            "observation": ("external_static_symbol_review_blocked" if blocked else
                            "external_declarations_observed_in_pinned_blob_bytes"),
        },
        "authority": dict(_AUTHORITY),
        "limitations": (
            "No external source is imported or executed. Matching a Git blob SHA-1 and finding "
            "top-level AST declarations do not authenticate the Git commit/tree, prove those "
            "symbols exist after runtime execution, check transitive imports, guarantee "
            "application compatibility or authorize integration, memory writes or deployment. "
            "The connected host must independently authenticate the pinned repo and commit."
        ),
    }
    canonical = json.dumps(result, sort_keys=True, separators=(",", ":"),
                           ensure_ascii=False, allow_nan=False).encode("utf-8")
    result["report_fingerprint_sha256"] = hashlib.sha256(canonical).hexdigest()
    return result


def prepare_pinned_external_symbol_review(
    *,
    candidate_path: Path,
    expected_candidate_sha256: str,
    parent_path: Path,
    expected_parent_sha256: str,
    supplied_source_bytes: Mapping[str, bytes],
    host_git_blob_sha1: Mapping[str, str],
    repository: str,
    host_observed_commit_sha1: str,
) -> dict[str, Any]:
    """Run the existing SHA-256 pinned lineage gate before symbol inspection."""
    inventory = prepare_pinned_import_readiness(
        candidate_path=candidate_path,
        expected_candidate_sha256=expected_candidate_sha256,
        parent_path=parent_path,
        expected_parent_sha256=expected_parent_sha256,
        host_external_blob_sha1=host_git_blob_sha1,
    )
    result = review_external_blob_symbols(
        required_external_symbols=inventory["external_dependencies"],
        supplied_source_bytes=supplied_source_bytes,
        host_git_blob_sha1=host_git_blob_sha1,
        repository=repository,
        host_observed_commit_sha1=host_observed_commit_sha1,
    )
    result["candidate_sha256"] = inventory["candidate_sha256"]
    result["parent_sha256"] = inventory["parent_sha256"]
    result["candidate_version"] = inventory["candidate_version"]
    result["pinned_inventory_report_sha256"] = inventory["report_fingerprint_sha256"]
    # The preceding content changes the report; rebind the fingerprint.
    unsigned = dict(result)
    unsigned.pop("report_fingerprint_sha256", None)
    result["report_fingerprint_sha256"] = hashlib.sha256(
        json.dumps(unsigned, sort_keys=True, separators=(",", ":"),
                   ensure_ascii=False, allow_nan=False).encode("utf-8")
    ).hexdigest()
    return result
