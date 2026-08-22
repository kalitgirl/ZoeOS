from __future__ import annotations
from dataclasses import dataclass, asdict
import hashlib, json

class InheritedLineageExecutionBoundCommitPreparationError(ValueError):
    pass

@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()
    def to_dict(self):
        return asdict(self)

def _canonical(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf-8")

def _sha(v):
    return hashlib.sha256(v).hexdigest()

class InheritedLineageExecutionBoundCommitPreparation:
    """
    Prepare a local commit only when the observed added-file set exactly matches
    a fingerprint-valid inherited-lineage hash-bound create execution receipt.

    Current source provenance and inherited provenance are preserved separately.
    Inherited lineage remains integrity evidence only and never changes commit
    scope or parent selection.

    Preparation-only: no staging, commit, push, merge, or promotion.
    """

    ALLOWED_SOURCES={"verified_candidate","verified_merge_commit"}

    @staticmethod
    def _source_rank(source):
        return 1 if source=="verified_merge_commit" else 0

    @classmethod
    def _verify_execution_receipt(cls,r):
        r=dict(r or {}); reasons=[]
        fp=str(r.get("file_write_execution_fingerprint") or "")
        m=dict(r); m.pop("file_write_execution_fingerprint",None)
        if r.get("schema_version")!=1:
            reasons.append("execution_receipt_schema_version")
        if len(fp)!=64:
            reasons.append("file_write_execution_fingerprint_missing")
        elif _sha(_canonical(m))!=fp:
            reasons.append("file_write_execution_fingerprint_mismatch")

        paths=list(r.get("written_paths") or [])
        hashes=dict(r.get("written_hashes") or {})
        if int(r.get("write_count") or 0)!=len(paths):
            reasons.append("write_count_mismatch")
        if set(paths)!=set(hashes):
            reasons.append("written_hash_map_mismatch")

        source=str(r.get("selected_source_kind") or "")
        rank=int(r.get("selected_source_rank") or 0)
        if source not in cls.ALLOWED_SOURCES:
            reasons.append("selected_source_kind_invalid")
        elif rank!=cls._source_rank(source):
            reasons.append("selected_source_rank_mismatch")

        inherited=r.get("selected_has_inherited_lineage")
        if inherited is True:
            inherited_source=str(r.get("selected_inherited_source_kind") or "")
            inherited_rank=int(r.get("selected_inherited_source_rank") or 0)
            if inherited_source not in cls.ALLOWED_SOURCES:
                reasons.append("selected_inherited_source_kind_invalid")
            elif inherited_rank!=cls._source_rank(inherited_source):
                reasons.append("selected_inherited_source_rank_mismatch")
            if r.get("selected_inherited_source_identity_preserved") is not True:
                reasons.append("selected_inherited_identity_preservation_required")
            if r.get("inherited_source_identity_preserved_through_execution") is not True:
                reasons.append("inherited_execution_identity_preservation_required")
        elif inherited is False:
            if any(r.get(k) is not None for k in (
                "selected_inherited_source_kind",
                "selected_inherited_source_rank",
                "selected_inherited_source_identity_preserved",
                "inherited_source_identity_preserved_through_execution",
            )):
                reasons.append("non_inherited_receipt_must_not_claim_inherited_fields")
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
                reasons.append(key+"_required")

        for key in (
            "repository_action_performed","git_command_executed",
            "staging_performed","commit_created","push_performed",
            "merge_performed","promotion_performed",
        ):
            if r.get(key) is not False:
                reasons.append(key+"_must_be_false")
        return tuple(dict.fromkeys(reasons))

    def build(self,execution_receipt,observed_changes,*,commit_message,component_version):
        receipt=dict(execution_receipt or {})
        observed=[dict(x or {}) for x in (observed_changes or [])]
        reasons=list(self._verify_execution_receipt(receipt))

        msg=str(commit_message or "").strip()
        if not msg:
            reasons.append("commit_message_required")
        if len(msg)>120:
            reasons.append("commit_message_too_long")
        if not str(component_version or "").strip():
            reasons.append("component_version_required")

        expected=dict(receipt.get("written_hashes") or {})
        seen=set(); normalized=[]
        for row in observed:
            path=str(row.get("path") or "").strip()
            status=str(row.get("status") or "").strip()
            hs=str(row.get("sha256") or "").strip().lower()
            if path in seen:
                reasons.append("duplicate_observed_path")
            seen.add(path)
            if status!="added":
                reasons.append("only_added_changes_allowed")
            if len(hs)!=64 or any(ch not in "0123456789abcdef" for ch in hs):
                reasons.append("observed_sha256_required")
            normalized.append({"path":path,"status":status,"sha256":hs})

        if set(seen)!=set(expected):
            reasons.append("observed_change_set_mismatch")
        for row in normalized:
            if row["path"] in expected and row["sha256"]!=expected[row["path"]]:
                reasons.append("observed_hash_mismatch")

        reasons=tuple(dict.fromkeys(reasons))
        if reasons:
            raise InheritedLineageExecutionBoundCommitPreparationError("|".join(reasons))

        normalized.sort(key=lambda x:x["path"])
        inherited=bool(receipt["selected_has_inherited_lineage"])
        prep={
            "schema_version":1,
            "component_version":str(component_version),
            "record_kind":"inherited_lineage_execution_bound_commit_preparation",
            "file_write_execution_fingerprint":receipt["file_write_execution_fingerprint"],
            "file_write_preparation_fingerprint":receipt["file_write_preparation_fingerprint"],
            "branch_action_receipt_fingerprint":receipt["branch_action_receipt_fingerprint"],
            "branch_name":receipt["branch_name"],
            "selected_parent_sha":receipt["selected_parent_sha"],
            "selected_source_kind":receipt["selected_source_kind"],
            "selected_source_rank":int(receipt["selected_source_rank"]),
            "selected_has_inherited_lineage":inherited,
            "selected_inherited_source_kind":receipt.get("selected_inherited_source_kind"),
            "selected_inherited_source_rank":receipt.get("selected_inherited_source_rank"),
            "selected_inherited_source_identity_preserved":receipt.get("selected_inherited_source_identity_preserved"),
            "current_source_identity_preserved_through_commit_preparation":True,
            "inherited_source_identity_preserved_through_commit_preparation":True if inherited else None,
            "inherited_lineage_remained_integrity_only":True,
            "observed_change_count":len(normalized),
            "observed_changes":normalized,
            "commit_message":msg,
            "changed_files_exactly_match_execution_receipt":True,
            "changed_hashes_exactly_match_execution_receipt":True,
            "added_only":True,
            "staging_permitted_next":True,
            "staging_performed":False,
            "commit_created":False,
            "repository_action_performed":False,
            "push_performed":False,
            "merge_performed":False,
            "promotion_performed":False,
            "preparation_only":True,
        }
        prep["commit_preparation_fingerprint"]=_sha(_canonical(prep))
        return prep

    @classmethod
    def verify(cls,p):
        p=dict(p or {}); reasons=[]
        fp=str(p.get("commit_preparation_fingerprint") or "")
        m=dict(p); m.pop("commit_preparation_fingerprint",None)
        if p.get("schema_version")!=1:
            reasons.append("schema_version")
        if len(fp)!=64:
            reasons.append("commit_preparation_fingerprint_missing")
        elif _sha(_canonical(m))!=fp:
            reasons.append("commit_preparation_fingerprint_mismatch")

        source=str(p.get("selected_source_kind") or "")
        rank=int(p.get("selected_source_rank") or 0)
        if source not in cls.ALLOWED_SOURCES:
            reasons.append("selected_source_kind_invalid")
        elif rank!=cls._source_rank(source):
            reasons.append("selected_source_rank_mismatch")

        inherited=p.get("selected_has_inherited_lineage")
        if inherited is True:
            inherited_source=str(p.get("selected_inherited_source_kind") or "")
            inherited_rank=int(p.get("selected_inherited_source_rank") or 0)
            if inherited_source not in cls.ALLOWED_SOURCES:
                reasons.append("selected_inherited_source_kind_invalid")
            elif inherited_rank!=cls._source_rank(inherited_source):
                reasons.append("selected_inherited_source_rank_mismatch")
            if p.get("selected_inherited_source_identity_preserved") is not True:
                reasons.append("selected_inherited_identity_preservation_required")
            if p.get("inherited_source_identity_preserved_through_commit_preparation") is not True:
                reasons.append("inherited_commit_preparation_identity_preservation_required")
        elif inherited is False:
            if any(p.get(k) is not None for k in (
                "selected_inherited_source_kind",
                "selected_inherited_source_rank",
                "selected_inherited_source_identity_preserved",
                "inherited_source_identity_preserved_through_commit_preparation",
            )):
                reasons.append("non_inherited_preparation_must_not_claim_inherited_fields")
        else:
            reasons.append("selected_has_inherited_lineage_required")

        if int(p.get("observed_change_count") or 0)!=len(p.get("observed_changes") or []):
            reasons.append("observed_change_count_mismatch")

        for key in (
            "current_source_identity_preserved_through_commit_preparation",
            "inherited_lineage_remained_integrity_only",
            "changed_files_exactly_match_execution_receipt",
            "changed_hashes_exactly_match_execution_receipt",
            "added_only","staging_permitted_next","preparation_only",
        ):
            if p.get(key) is not True:
                reasons.append(key+"_required")

        for key in (
            "staging_performed","commit_created","repository_action_performed",
            "push_performed","merge_performed","promotion_performed",
        ):
            if p.get(key) is not False:
                reasons.append(key+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
