import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.inherited_lineage_execution_bound_commit_preparation import (
    InheritedLineageExecutionBoundCommitPreparation,
    InheritedLineageExecutionBoundCommitPreparationError,
)

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
A="zoeos_integration/new_alpha.py"; B="tests/test_new_alpha.py"
HA=hashlib.sha256(b"alpha\n").hexdigest(); HB=hashlib.sha256(b"beta\n").hexdigest()

def receipt(source="verified_merge_commit",inherited="verified_merge_commit"):
    inherited_present=inherited is not None
    r={
        "schema_version":1,"component_version":"1.21.5.5.19.36",
        "record_kind":"inherited_lineage_hash_bound_create_execution_receipt",
        "file_write_preparation_fingerprint":"a"*64,
        "branch_action_receipt_fingerprint":"b"*64,
        "branch_name":"agent/example",
        "selected_parent_sha":"bab1efb402c21be624336191f080bb17a1929b14",
        "selected_source_kind":source,
        "selected_source_rank":1 if source=="verified_merge_commit" else 0,
        "selected_has_inherited_lineage":inherited_present,
        "selected_inherited_source_kind":inherited,
        "selected_inherited_source_rank":None if inherited is None else (1 if inherited=="verified_merge_commit" else 0),
        "selected_inherited_source_identity_preserved":None if inherited is None else True,
        "current_source_identity_preserved_through_execution":True,
        "inherited_source_identity_preserved_through_execution":None if inherited is None else True,
        "inherited_lineage_remained_integrity_only":True,
        "write_count":2,"written_paths":[A,B],"written_hashes":{A:HA,B:HB},
        "all_targets_were_absent_before_write":True,
        "all_content_hashes_matched_before_write":True,
        "all_post_write_hashes_verified":True,
        "atomic_file_replacement_used":True,
        "workspace_only_file_mutation":True,
        "repository_action_performed":False,"git_command_executed":False,
        "staging_performed":False,"commit_created":False,"push_performed":False,
        "merge_performed":False,"promotion_performed":False,
    }
    r["file_write_execution_fingerprint"]=hashlib.sha256(c(r)).hexdigest()
    return r

def observed():
    return [{"path":A,"status":"added","sha256":HA},{"path":B,"status":"added","sha256":HB}]

g=InheritedLineageExecutionBoundCommitPreparation()
p=g.build(receipt(),observed(),commit_message="prepare inherited-lineage exact-set staging",component_version="1.21.5.5.19.37")
assert g.verify(p).ok
assert p["selected_inherited_source_kind"]=="verified_merge_commit"
assert p["inherited_source_identity_preserved_through_commit_preparation"] is True
assert p["staging_performed"] is False

assert g.verify(g.build(receipt("verified_candidate",None),observed(),commit_message="candidate",component_version="1.21.5.5.19.37")).ok
assert g.verify(g.build(receipt("verified_merge_commit","verified_candidate"),observed(),commit_message="inherited candidate",component_version="1.21.5.5.19.37")).ok

p2=g.build(receipt(),observed(),commit_message="prepare inherited-lineage exact-set staging",component_version="1.21.5.5.19.37")
assert p2["commit_preparation_fingerprint"]==p["commit_preparation_fingerprint"]

for changes,needle in [
    (observed()[:1],"observed_change_set_mismatch"),
    (observed()+[{"path":"tests/extra.py","status":"added","sha256":"9"*64}],"observed_change_set_mismatch"),
]:
    try:
        g.build(receipt(),changes,commit_message="x",component_version="1.21.5.5.19.37")
        raise AssertionError
    except InheritedLineageExecutionBoundCommitPreparationError as exc:
        assert needle in str(exc)

wrong=observed(); wrong[0]["sha256"]="9"*64
try:
    g.build(receipt(),wrong,commit_message="x",component_version="1.21.5.5.19.37")
    raise AssertionError
except InheritedLineageExecutionBoundCommitPreparationError as exc:
    assert "observed_hash_mismatch" in str(exc)

modified=observed(); modified[0]["status"]="modified"
try:
    g.build(receipt(),modified,commit_message="x",component_version="1.21.5.5.19.37")
    raise AssertionError
except InheritedLineageExecutionBoundCommitPreparationError as exc:
    assert "only_added_changes_allowed" in str(exc)

bad=receipt(); bad["selected_source_rank"]=0
try:
    g.build(bad,observed(),commit_message="x",component_version="1.21.5.5.19.37")
    raise AssertionError
except InheritedLineageExecutionBoundCommitPreparationError as exc:
    assert "file_write_execution_fingerprint_mismatch" in str(exc)

bad=receipt(); bad["selected_inherited_source_rank"]=0
try:
    g.build(bad,observed(),commit_message="x",component_version="1.21.5.5.19.37")
    raise AssertionError
except InheritedLineageExecutionBoundCommitPreparationError as exc:
    assert "file_write_execution_fingerprint_mismatch" in str(exc)

changed=dict(p); changed["selected_inherited_source_kind"]="verified_candidate"
assert "commit_preparation_fingerprint_mismatch" in g.verify(changed).reasons

false=dict(p); false["staging_performed"]=True
false.pop("commit_preparation_fingerprint")
false["commit_preparation_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "staging_performed_must_be_false" in g.verify(false).reasons

promoted=dict(p); promoted["promotion_performed"]=True
promoted.pop("commit_preparation_fingerprint")
promoted["commit_preparation_fingerprint"]=hashlib.sha256(c(promoted)).hexdigest()
assert "promotion_performed_must_be_false" in g.verify(promoted).reasons

print(json.dumps({
    "exact_observed_change_set_allows_commit_preparation":"pass",
    "current_source_identity_preserved":"pass",
    "inherited_merge_lineage_preserved":"pass",
    "inherited_candidate_lineage_preserved":"pass",
    "non_inherited_candidate_supported":"pass",
    "preparation_is_deterministic":"pass",
    "missing_change_rejected":"pass",
    "extra_change_rejected":"pass",
    "changed_hash_mismatch_rejected":"pass",
    "non_added_change_rejected":"pass",
    "current_source_rank_tamper_rejected":"pass",
    "inherited_source_rank_tamper_rejected":"pass",
    "preparation_tamper_detected":"pass",
    "false_staging_claim_rejected":"pass",
    "false_promotion_claim_rejected":"pass"
},indent=2))
