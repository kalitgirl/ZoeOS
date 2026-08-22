from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
import hashlib
import json
import os
import tempfile


class InheritedLineageHashBoundCreateExecutorError(ValueError):
    pass


@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()

    def to_dict(self):
        return asdict(self)


def _canonical(value):
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def _sha256(value):
    return hashlib.sha256(value).hexdigest()


class InheritedLineageHashBoundCreateExecutor:
    """
    Perform the first real file mutation from an inherited-lineage-aware,
    hash-bound create-only preparation.

    Safety guarantees:
    - preparation fingerprint must verify;
    - only the prepared exact path set is accepted;
    - supplied content SHA-256 must match the prepared hash before writing;
    - targets must not already exist;
    - each file is fsynced and atomically replaced from a temp file;
    - post-write hashes are reverified;
    - current and inherited provenance are preserved independently.

    Workspace-only. No Git staging, commit, push, merge, release, or promotion.
    """

    ALLOWED_SOURCES = {"verified_candidate", "verified_merge_commit"}

    @staticmethod
    def _source_rank(source: str) -> int:
        return 1 if source == "verified_merge_commit" else 0

    @classmethod
    def _verify_preparation(cls, prep):
        p = dict(prep or {})
        reasons = []

        fp = str(p.get("file_write_preparation_fingerprint") or "")
        material = dict(p)
        material.pop("file_write_preparation_fingerprint", None)

        if p.get("schema_version") != 1:
            reasons.append("preparation_schema_version")
        if len(fp) != 64:
            reasons.append("file_write_preparation_fingerprint_missing")
        elif _sha256(_canonical(material)) != fp:
            reasons.append("file_write_preparation_fingerprint_mismatch")

        if p.get("branch_base_sha") != p.get("selected_parent_sha"):
            reasons.append("branch_base_must_equal_selected_parent")
        if p.get("initial_branch_head_sha") != p.get("branch_base_sha"):
            reasons.append("initial_head_must_equal_base")

        source = str(p.get("selected_source_kind") or "")
        rank = int(p.get("selected_source_rank") or 0)
        if source not in cls.ALLOWED_SOURCES:
            reasons.append("selected_source_kind_invalid")
        elif rank != cls._source_rank(source):
            reasons.append("selected_source_rank_mismatch")

        inherited = p.get("selected_has_inherited_lineage")
        if inherited is True:
            inherited_source = str(
                p.get("selected_inherited_source_kind") or ""
            )
            inherited_rank = int(
                p.get("selected_inherited_source_rank") or 0
            )
            if inherited_source not in cls.ALLOWED_SOURCES:
                reasons.append("selected_inherited_source_kind_invalid")
            elif inherited_rank != cls._source_rank(inherited_source):
                reasons.append("selected_inherited_source_rank_mismatch")
            if (
                p.get("selected_inherited_source_identity_preserved")
                is not True
            ):
                reasons.append(
                    "selected_inherited_identity_preservation_required"
                )
            if (
                p.get(
                    "inherited_source_identity_preserved_through_write_preparation"
                )
                is not True
            ):
                reasons.append(
                    "inherited_write_preparation_identity_preservation_required"
                )
        elif inherited is False:
            if (
                p.get("selected_inherited_source_kind") is not None
                or p.get("selected_inherited_source_rank") is not None
                or p.get(
                    "selected_inherited_source_identity_preserved"
                )
                is not None
                or p.get(
                    "inherited_source_identity_preserved_through_write_preparation"
                )
                is not None
            ):
                reasons.append(
                    "non_inherited_preparation_must_not_claim_inherited_fields"
                )
        else:
            reasons.append("selected_has_inherited_lineage_required")

        writes = list(p.get("writes") or [])
        if not writes:
            reasons.append("writes_required")
        if int(p.get("write_count") or 0) != len(writes):
            reasons.append("write_count_mismatch")

        seen = set()
        for row in writes:
            path = str(row.get("path") or "")
            if path in seen:
                reasons.append("duplicate_write_path")
            seen.add(path)
            if row.get("operation") != "create":
                reasons.append("only_create_operations_allowed")
            if ".." in path.split("/"):
                reasons.append("path_traversal_forbidden")
            if not (
                path.startswith("zoeos_integration/")
                or path.startswith("tests/")
            ):
                reasons.append("unsafe_write_path")
            content_sha = str(row.get("content_sha256") or "")
            if len(content_sha) != 64:
                reasons.append("content_sha256_required")

        for key in (
            "current_source_identity_preserved_through_write_preparation",
            "inherited_lineage_remained_integrity_only",
            "branch_receipt_revalidation_required",
            "create_only",
            "content_hash_binding_required",
            "preparation_only",
        ):
            if p.get(key) is not True:
                reasons.append(key + "_required")

        for key in (
            "files_modified",
            "repository_action_performed",
            "commit_created",
            "push_performed",
            "merge_performed",
            "promotion_performed",
        ):
            if p.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return tuple(dict.fromkeys(reasons))

    @staticmethod
    def _resolve_target(root: Path, relative_path: str) -> Path:
        target = (root / relative_path).resolve()
        try:
            target.relative_to(root)
        except ValueError as exc:
            raise InheritedLineageHashBoundCreateExecutorError(
                "target_escapes_workspace"
            ) from exc
        return target

    def execute(
        self,
        preparation,
        contents,
        workspace,
        *,
        component_version,
    ):
        prep = dict(preparation or {})
        supplied = dict(contents or {})
        reasons = list(self._verify_preparation(prep))

        root = Path(workspace).expanduser().resolve()
        if not root.is_dir():
            reasons.append("workspace_directory_required")
        if not str(component_version or "").strip():
            reasons.append("component_version_required")

        expected = {
            row["path"]: row["content_sha256"]
            for row in prep.get("writes") or []
        }

        if set(supplied) != set(expected):
            reasons.append("supplied_content_path_set_mismatch")

        encoded = {}
        for path, value in supplied.items():
            if not isinstance(value, (str, bytes)):
                reasons.append("content_must_be_text_or_bytes")
                continue
            data = value.encode("utf-8") if isinstance(value, str) else value
            encoded[path] = data
            if path in expected and _sha256(data) != expected[path]:
                reasons.append("supplied_content_hash_mismatch")

        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise InheritedLineageHashBoundCreateExecutorError(
                "|".join(reasons)
            )

        targets = {
            path: self._resolve_target(root, path)
            for path in expected
        }
        for target in targets.values():
            if target.exists():
                raise InheritedLineageHashBoundCreateExecutorError(
                    "target_already_exists"
                )

        written_paths = []
        try:
            for path in sorted(expected):
                target = targets[path]
                target.parent.mkdir(parents=True, exist_ok=True)
                fd, tmp_name = tempfile.mkstemp(
                    prefix=".zoeos-create-",
                    dir=str(target.parent),
                )
                tmp = Path(tmp_name)
                try:
                    with os.fdopen(fd, "wb") as handle:
                        handle.write(encoded[path])
                        handle.flush()
                        os.fsync(handle.fileno())
                    if _sha256(tmp.read_bytes()) != expected[path]:
                        raise InheritedLineageHashBoundCreateExecutorError(
                            "temp_file_hash_mismatch"
                        )
                    os.replace(tmp, target)
                    if _sha256(target.read_bytes()) != expected[path]:
                        raise InheritedLineageHashBoundCreateExecutorError(
                            "post_write_hash_mismatch"
                        )
                    written_paths.append(path)
                finally:
                    if tmp.exists():
                        tmp.unlink()
        except Exception:
            for path in written_paths:
                target = targets[path]
                if target.exists():
                    target.unlink()
            raise

        written_hashes = {
            path: _sha256(targets[path].read_bytes())
            for path in sorted(expected)
        }
        if written_hashes != {
            path: expected[path] for path in sorted(expected)
        }:
            raise InheritedLineageHashBoundCreateExecutorError(
                "final_written_hash_map_mismatch"
            )

        inherited = bool(prep["selected_has_inherited_lineage"])

        receipt = {
            "schema_version": 1,
            "component_version": str(component_version),
            "record_kind":
                "inherited_lineage_hash_bound_create_execution_receipt",
            "file_write_preparation_fingerprint":
                prep["file_write_preparation_fingerprint"],
            "branch_action_receipt_fingerprint":
                prep["branch_action_receipt_fingerprint"],
            "branch_name": prep["branch_name"],
            "selected_parent_sha": prep["selected_parent_sha"],
            "selected_source_kind": prep["selected_source_kind"],
            "selected_source_rank": int(prep["selected_source_rank"]),
            "selected_has_inherited_lineage": inherited,
            "selected_inherited_source_kind":
                prep.get("selected_inherited_source_kind"),
            "selected_inherited_source_rank":
                prep.get("selected_inherited_source_rank"),
            "selected_inherited_source_identity_preserved":
                prep.get("selected_inherited_source_identity_preserved"),
            "current_source_identity_preserved_through_execution": True,
            "inherited_source_identity_preserved_through_execution":
                True if inherited else None,
            "inherited_lineage_remained_integrity_only": True,
            "write_count": len(written_paths),
            "written_paths": sorted(written_paths),
            "written_hashes": written_hashes,
            "all_targets_were_absent_before_write": True,
            "all_content_hashes_matched_before_write": True,
            "all_post_write_hashes_verified": True,
            "atomic_file_replacement_used": True,
            "workspace_only_file_mutation": True,
            "repository_action_performed": False,
            "git_command_executed": False,
            "staging_performed": False,
            "commit_created": False,
            "push_performed": False,
            "merge_performed": False,
            "promotion_performed": False,
        }
        receipt["file_write_execution_fingerprint"] = _sha256(
            _canonical(receipt)
        )
        return receipt

    @classmethod
    def verify_receipt(cls, receipt):
        r = dict(receipt or {})
        reasons = []

        fp = str(r.get("file_write_execution_fingerprint") or "")
        material = dict(r)
        material.pop("file_write_execution_fingerprint", None)

        if r.get("schema_version") != 1:
            reasons.append("schema_version")
        if len(fp) != 64:
            reasons.append("file_write_execution_fingerprint_missing")
        elif _sha256(_canonical(material)) != fp:
            reasons.append("file_write_execution_fingerprint_mismatch")

        paths = list(r.get("written_paths") or [])
        hashes = dict(r.get("written_hashes") or {})
        if int(r.get("write_count") or 0) != len(paths):
            reasons.append("write_count_mismatch")
        if set(paths) != set(hashes):
            reasons.append("written_hash_map_mismatch")

        source = str(r.get("selected_source_kind") or "")
        rank = int(r.get("selected_source_rank") or 0)
        if source not in cls.ALLOWED_SOURCES:
            reasons.append("selected_source_kind_invalid")
        elif rank != cls._source_rank(source):
            reasons.append("selected_source_rank_mismatch")

        inherited = r.get("selected_has_inherited_lineage")
        if inherited is True:
            inherited_source = str(
                r.get("selected_inherited_source_kind") or ""
            )
            inherited_rank = int(
                r.get("selected_inherited_source_rank") or 0
            )
            if inherited_source not in cls.ALLOWED_SOURCES:
                reasons.append("selected_inherited_source_kind_invalid")
            elif inherited_rank != cls._source_rank(inherited_source):
                reasons.append("selected_inherited_source_rank_mismatch")
            if (
                r.get(
                    "selected_inherited_source_identity_preserved"
                )
                is not True
            ):
                reasons.append(
                    "selected_inherited_identity_preservation_required"
                )
            if (
                r.get(
                    "inherited_source_identity_preserved_through_execution"
                )
                is not True
            ):
                reasons.append(
                    "inherited_source_identity_preserved_through_execution_required"
                )
        elif inherited is False:
            if (
                r.get("selected_inherited_source_kind") is not None
                or r.get("selected_inherited_source_rank") is not None
                or r.get(
                    "selected_inherited_source_identity_preserved"
                )
                is not None
                or r.get(
                    "inherited_source_identity_preserved_through_execution"
                )
                is not None
            ):
                reasons.append(
                    "non_inherited_receipt_must_not_claim_inherited_fields"
                )
        else:
            reasons.append("selected_has_inherited_lineage_required")

        for key in (
            "current_source_identity_preserved_through_execution",
            "inherited_lineage_remained_integrity_only",
            "all_targets_were_absent_before_write",
            "all_content_hashes_matched_before_write",
            "all_post_write_hashes_verified",
            "atomic_file_replacement_used",
            "workspace_only_file_mutation",
        ):
            if r.get(key) is not True:
                reasons.append(key + "_required")

        for key in (
            "repository_action_performed",
            "git_command_executed",
            "staging_performed",
            "commit_created",
            "push_performed",
            "merge_performed",
            "promotion_performed",
        ):
            if r.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return Verification(not reasons, tuple(dict.fromkeys(reasons)))
