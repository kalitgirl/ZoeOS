import hashlib,json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from zoeos_integration.inherited_lineage_hash_bound_create_executor import (
    InheritedLineageHashBoundCreateExecutor,
    InheritedLineageHashBoundCreateExecutorError,
)

def c(v):
    return json.dumps(v,sort_keys=True,separators=(",",":")).encode()

A="zoeos_integration/new_alpha.py"
B="tests/test_new_alpha.py"
CA="alpha\n"
CB="beta\n"
HA=hashlib.sha256(CA.encode()).hexdigest()
HB=hashlib.sha256(CB.encode()).hexdigest()

def prep(source="verified_merge_commit", inherited="verified_merge_commit"):
    inherited_present=inherited is not None
    p={
        "schema_version":1,
        "component_version":"1.21.5.5.19.35",
        "record_kind":"inherited_lineage_receipt_bound_file_write_preparation",
        "branch_action_receipt_fingerprint":"a"*64,
        "inherited_lineage_next_step_fingerprint":"b"*64,
        "stable_parent_selection_fingerprint":"c"*64,
        "branch_name":"agent/example",
        "selected_parent_sha":"b4cf4eaaed6d2df72a14115cbf3ce02b213c2981",
        "branch_base_sha":"b4cf4eaaed6d2df72a14115cbf3ce02b213c2981",
        "initial_branch_head_sha":"b4cf4eaaed6d2df72a14115cbf3ce02b213c2981",
        "selected_source_kind":source,
        "selected_source_rank":1 if source=="verified_merge_commit" else 0,
        "selected_has_inherited_lineage":inherited_present,
        "selected_inherited_source_kind":inherited,
        "selected_inherited_source_rank":(
            None if inherited is None
            else (1 if inherited=="verified_merge_commit" else 0)
        ),
        "selected_inherited_source_identity_preserved":(
            None if inherited is None else True
        ),
        "current_source_identity_preserved_through_write_preparation":True,
        "inherited_source_identity_preserved_through_write_preparation":(
            None if inherited is None else True
        ),
        "inherited_lineage_remained_integrity_only":True,
        "branch_receipt_revalidation_required":True,
        "write_count":2,
        "writes":[
            {"path":A,"operation":"create","content_sha256":HA},
            {"path":B,"operation":"create","content_sha256":HB},
        ],
        "create_only":True,
        "allowed_path_prefixes":["zoeos_integration/","tests/"],
        "content_hash_binding_required":True,
        "preparation_only":True,
        "files_modified":False,
        "repository_action_performed":False,
        "commit_created":False,
        "push_performed":False,
        "merge_performed":False,
        "promotion_performed":False,
    }
    p["file_write_preparation_fingerprint"]=hashlib.sha256(c(p)).hexdigest()
    return p

e=InheritedLineageHashBoundCreateExecutor()

with tempfile.TemporaryDirectory() as td:
    r=e.execute(
        prep(),
        {A:CA,B:CB},
        td,
        component_version="1.21.5.5.19.36",
    )
    assert e.verify_receipt(r).ok
    assert (Path(td)/A).read_text()==CA
    assert (Path(td)/B).read_text()==CB
    assert r["selected_source_kind"]=="verified_merge_commit"
    assert r["selected_inherited_source_kind"]=="verified_merge_commit"
    assert r["inherited_source_identity_preserved_through_execution"] is True
    assert r["staging_performed"] is False

with tempfile.TemporaryDirectory() as td:
    r=e.execute(
        prep("verified_candidate",None),
        {A:CA,B:CB},
        td,
        component_version="1.21.5.5.19.36",
    )
    assert e.verify_receipt(r).ok
    assert r["selected_has_inherited_lineage"] is False

with tempfile.TemporaryDirectory() as td:
    r=e.execute(
        prep("verified_merge_commit","verified_candidate"),
        {A:CA,B:CB},
        td,
        component_version="1.21.5.5.19.36",
    )
    assert e.verify_receipt(r).ok
    assert r["selected_inherited_source_kind"]=="verified_candidate"

with tempfile.TemporaryDirectory() as td:
    try:
        e.execute(
            prep(),
            {A:"wrong\n",B:CB},
            td,
            component_version="1.21.5.5.19.36",
        )
        raise AssertionError
    except InheritedLineageHashBoundCreateExecutorError as exc:
        assert "supplied_content_hash_mismatch" in str(exc)

with tempfile.TemporaryDirectory() as td:
    try:
        e.execute(
            prep(),
            {A:CA},
            td,
            component_version="1.21.5.5.19.36",
        )
        raise AssertionError
    except InheritedLineageHashBoundCreateExecutorError as exc:
        assert "supplied_content_path_set_mismatch" in str(exc)

with tempfile.TemporaryDirectory() as td:
    target=Path(td)/A
    target.parent.mkdir(parents=True)
    target.write_text("existing\n")
    try:
        e.execute(
            prep(),
            {A:CA,B:CB},
            td,
            component_version="1.21.5.5.19.36",
        )
        raise AssertionError
    except InheritedLineageHashBoundCreateExecutorError as exc:
        assert "target_already_exists" in str(exc)

bad=prep()
bad["selected_source_rank"]=0
with tempfile.TemporaryDirectory() as td:
    try:
        e.execute(
            bad,
            {A:CA,B:CB},
            td,
            component_version="1.21.5.5.19.36",
        )
        raise AssertionError
    except InheritedLineageHashBoundCreateExecutorError as exc:
        assert "file_write_preparation_fingerprint_mismatch" in str(exc)

bad=prep()
bad["selected_inherited_source_rank"]=0
with tempfile.TemporaryDirectory() as td:
    try:
        e.execute(
            bad,
            {A:CA,B:CB},
            td,
            component_version="1.21.5.5.19.36",
        )
        raise AssertionError
    except InheritedLineageHashBoundCreateExecutorError as exc:
        assert "file_write_preparation_fingerprint_mismatch" in str(exc)

with tempfile.TemporaryDirectory() as td:
    r=e.execute(
        prep(),
        {A:CA,B:CB},
        td,
        component_version="1.21.5.5.19.36",
    )

changed=dict(r)
changed["selected_inherited_source_kind"]="verified_candidate"
assert (
    "file_write_execution_fingerprint_mismatch"
    in e.verify_receipt(changed).reasons
)

false=dict(r)
false["commit_created"]=True
false.pop("file_write_execution_fingerprint")
false["file_write_execution_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "commit_created_must_be_false" in e.verify_receipt(false).reasons

promoted=dict(r)
promoted["promotion_performed"]=True
promoted.pop("file_write_execution_fingerprint")
promoted["file_write_execution_fingerprint"]=hashlib.sha256(c(promoted)).hexdigest()
assert "promotion_performed_must_be_false" in e.verify_receipt(promoted).reasons

print(json.dumps({
    "hash_bound_create_execution_succeeds":"pass",
    "current_source_identity_preserved":"pass",
    "inherited_merge_lineage_preserved":"pass",
    "inherited_candidate_lineage_preserved":"pass",
    "non_inherited_candidate_supported":"pass",
    "wrong_content_hash_rejected":"pass",
    "incomplete_content_set_rejected":"pass",
    "existing_target_overwrite_rejected":"pass",
    "current_source_rank_tamper_rejected":"pass",
    "inherited_source_rank_tamper_rejected":"pass",
    "receipt_tamper_detected":"pass",
    "false_commit_claim_rejected":"pass",
    "false_promotion_claim_rejected":"pass"
},indent=2))
