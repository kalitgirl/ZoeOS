from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
import hashlib
import json
import subprocess


class MergedLineageExactSetStagingExecutorError(ValueError):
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


class MergedLineageExactSetStagingExecutor:
    """
    Stage only the exact added-file set authorized by a merged-lineage
    execution-bound commit preparation.

    Safety:
    - preparation fingerprint must verify;
    - selected source kind/rank are preserved;
    - index must be clean before staging;
    - working-tree hashes are verified before staging;
    - only the authorized path set is staged;
    - staged blob hashes are verified after staging;
    - no commit, push, merge, release, or promotion occurs.
    """

    @staticmethod
    def _run(repo: Path, *args: str, binary: bool = False):
        proc = subprocess.run(
            ["git", *args],
            cwd=str(repo),
            capture_output=True,
            text=not binary,
            check=False,
        )
        if proc.returncode != 0:
            stderr = (
                proc.stderr.decode(errors="replace")
                if binary else proc.stderr
            )
            raise MergedLineageExactSetStagingExecutorError(
                "git_command_failed:" + " ".join(args) + ":" + stderr.strip()
            )
        return proc.stdout

    @staticmethod
    def _verify_preparation(p):
        p=dict(p or {})
        reasons=[]

        fp=str(p.get("commit_preparation_fingerprint") or "")
        material=dict(p)
        material.pop("commit_preparation_fingerprint",None)

        if p.get("schema_version")!=1:
            reasons.append("commit_preparation_schema_version")
        if len(fp)!=64:
            reasons.append("commit_preparation_fingerprint_missing")
        elif _sha256(_canonical(material))!=fp:
            reasons.append("commit_preparation_fingerprint_mismatch")

        source=str(p.get("selected_source_kind") or "")
        rank=int(p.get("selected_source_rank") or 0)
        if source=="verified_merge_commit":
            if rank!=1:
                reasons.append("verified_merge_source_rank_must_be_one")
            if p.get("merged_lineage_choice_preserved") is not True:
                reasons.append("merged_lineage_choice_must_be_preserved")
        elif source=="verified_candidate":
            if rank!=0:
                reasons.append("verified_candidate_source_rank_must_be_zero")
            if p.get("merged_lineage_choice_preserved") is not False:
                reasons.append("candidate_choice_must_not_claim_merge_lineage")
        else:
            reasons.append("selected_source_kind_invalid")

        changes=list(p.get("observed_changes") or [])
        if int(p.get("observed_change_count") or 0)!=len(changes):
            reasons.append("observed_change_count_mismatch")
        for row in changes:
            if row.get("status")!="added":
                reasons.append("only_added_changes_allowed")
            path=str(row.get("path") or "")
            if ".." in path.split("/"):
                reasons.append("path_traversal_forbidden")
            hs=str(row.get("sha256") or "")
            if len(hs)!=64:
                reasons.append("observed_sha256_required")

        for key in (
            "selection_source_identity_preserved_through_commit_preparation",
            "changed_files_exactly_match_execution_receipt",
            "changed_hashes_exactly_match_execution_receipt",
            "added_only",
            "staging_permitted_next",
            "preparation_only",
        ):
            if p.get(key) is not True:
                reasons.append(key+"_required")

        for key in (
            "staging_performed","commit_created","repository_action_performed",
            "push_performed","merge_performed","promotion_performed",
        ):
            if p.get(key) is not False:
                reasons.append(key+"_must_be_false")

        return tuple(dict.fromkeys(reasons))

    @staticmethod
    def _workspace_hash(repo: Path, path: str):
        target=(repo/path).resolve()
        try:
            target.relative_to(repo)
        except ValueError as exc:
            raise MergedLineageExactSetStagingExecutorError(
                "target_escapes_repository"
            ) from exc
        if not target.is_file():
            raise MergedLineageExactSetStagingExecutorError(
                "authorized_file_missing"
            )
        return _sha256(target.read_bytes())

    @staticmethod
    def _staged_snapshot(repo: Path):
        out=MergedLineageExactSetStagingExecutor._run(
            repo,"diff","--cached","--name-only","--diff-filter=A"
        )
        paths=[line.strip() for line in out.splitlines() if line.strip()]
        hashes={}
        for path in paths:
            blob=MergedLineageExactSetStagingExecutor._run(
                repo,"show",f":{path}",binary=True
            )
            hashes[path]=_sha256(blob)
        return sorted(paths),hashes

    def execute(self, preparation, repository, *, component_version):
        prep=dict(preparation or {})
        reasons=list(self._verify_preparation(prep))
        repo=Path(repository).expanduser().resolve()

        if not repo.is_dir():
            reasons.append("repository_directory_required")
        if not (repo/".git").exists():
            reasons.append("git_repository_required")
        if not str(component_version or "").strip():
            reasons.append("component_version_required")

        reasons=tuple(dict.fromkeys(reasons))
        if reasons:
            raise MergedLineageExactSetStagingExecutorError("|".join(reasons))

        pre_index=self._run(repo,"diff","--cached","--name-only").strip()
        if pre_index:
            raise MergedLineageExactSetStagingExecutorError(
                "index_must_be_clean_before_staging"
            )

        expected={
            row["path"]:row["sha256"]
            for row in prep["observed_changes"]
        }
        for path,expected_hash in expected.items():
            actual=self._workspace_hash(repo,path)
            if actual!=expected_hash:
                raise MergedLineageExactSetStagingExecutorError(
                    "working_tree_hash_mismatch"
                )

        paths=sorted(expected)
        self._run(repo,"add","--",*paths)

        staged_paths,staged_hashes=self._staged_snapshot(repo)
        if staged_paths!=paths:
            raise MergedLineageExactSetStagingExecutorError(
                "staged_path_set_mismatch"
            )
        if staged_hashes!=expected:
            raise MergedLineageExactSetStagingExecutorError(
                "staged_blob_hash_mismatch"
            )

        receipt={
            "schema_version":1,
            "component_version":str(component_version),
            "record_kind":"merged_lineage_exact_set_staging_execution_receipt",
            "commit_preparation_fingerprint":
                prep["commit_preparation_fingerprint"],
            "file_write_execution_fingerprint":
                prep["file_write_execution_fingerprint"],
            "branch_name":prep["branch_name"],
            "selected_parent_sha":prep["selected_parent_sha"],
            "selected_source_kind":prep["selected_source_kind"],
            "selected_source_rank":int(prep["selected_source_rank"]),
            "merged_lineage_choice_preserved":
                prep["merged_lineage_choice_preserved"],
            "selection_source_identity_preserved_through_staging":True,
            "staged_count":len(paths),
            "staged_paths":paths,
            "staged_hashes":staged_hashes,
            "index_was_clean_before_staging":True,
            "working_tree_hashes_verified_before_staging":True,
            "exact_path_set_staged":True,
            "staged_blob_hashes_verified":True,
            "staging_performed":True,
            "commit_created":False,
            "push_performed":False,
            "merge_performed":False,
            "promotion_performed":False,
        }
        receipt["staging_execution_fingerprint"]=_sha256(
            _canonical(receipt)
        )
        return receipt

    @staticmethod
    def verify_receipt(r):
        r=dict(r or {})
        reasons=[]

        fp=str(r.get("staging_execution_fingerprint") or "")
        material=dict(r)
        material.pop("staging_execution_fingerprint",None)

        if r.get("schema_version")!=1:
            reasons.append("schema_version")
        if len(fp)!=64:
            reasons.append("staging_execution_fingerprint_missing")
        elif _sha256(_canonical(material))!=fp:
            reasons.append("staging_execution_fingerprint_mismatch")

        paths=list(r.get("staged_paths") or [])
        hashes=dict(r.get("staged_hashes") or {})
        if int(r.get("staged_count") or 0)!=len(paths):
            reasons.append("staged_count_mismatch")
        if set(paths)!=set(hashes):
            reasons.append("staged_hash_map_mismatch")

        source=str(r.get("selected_source_kind") or "")
        rank=int(r.get("selected_source_rank") or 0)
        if source=="verified_merge_commit":
            if rank!=1:
                reasons.append("verified_merge_source_rank_must_be_one")
            if r.get("merged_lineage_choice_preserved") is not True:
                reasons.append("merged_lineage_choice_must_be_preserved")
        elif source=="verified_candidate":
            if rank!=0:
                reasons.append("verified_candidate_source_rank_must_be_zero")
        else:
            reasons.append("selected_source_kind_invalid")

        for key in (
            "selection_source_identity_preserved_through_staging",
            "index_was_clean_before_staging",
            "working_tree_hashes_verified_before_staging",
            "exact_path_set_staged",
            "staged_blob_hashes_verified",
            "staging_performed",
        ):
            if r.get(key) is not True:
                reasons.append(key+"_required")

        for key in (
            "commit_created","push_performed",
            "merge_performed","promotion_performed",
        ):
            if r.get(key) is not False:
                reasons.append(key+"_must_be_false")

        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
