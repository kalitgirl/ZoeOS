import hashlib,json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from zoeos_integration.bounded_state_history_writer import (
    BoundedStateHistoryWriter,
    BoundedStateHistoryWriterError,
)

def c(v):
    return json.dumps(v,sort_keys=True,separators=(",",":")).encode()

def state(tag):
    s={
        "schema_version":1,
        "stable_lineage":[{"tag":tag}],
        "failed_learning":[],
        "held_candidates":[],
    }
    s["state_fingerprint"]=hashlib.sha256(c(s)).hexdigest()
    return s

writer=BoundedStateHistoryWriter(max_generations=3)

with tempfile.TemporaryDirectory() as td:
    root=Path(td)/"history"
    r1=writer.write(
        state("one"),root,
        generation=1,
        component_version="1.21.5.5.12",
    )
    assert writer.verify_receipt(r1).ok
    assert Path(r1["state_path"]).exists()
    assert Path(r1["index_path"]).exists()

    r2=writer.write(
        state("two"),root,
        generation=2,
        component_version="1.21.5.5.12",
    )
    index=json.loads((root/"history_index.json").read_text())
    assert index["generation_count"]==2
    assert index["latest_generation"]==2
    assert [x["generation"] for x in index["generations"]]==[1,2]
    assert writer.verify_receipt(r2).ok

    try:
        writer.write(
            state("replay"),root,
            generation=2,
            component_version="1.21.5.5.12",
        )
        raise AssertionError("generation replay accepted")
    except BoundedStateHistoryWriterError as exc:
        assert "generation_already_exists" in str(exc)

    try:
        writer.write(
            state("zero"),root,
            generation=1,
            component_version="1.21.5.5.12",
        )
        raise AssertionError("nonmonotonic generation accepted")
    except BoundedStateHistoryWriterError as exc:
        assert "generation_already_exists" in str(exc)

    writer.write(
        state("three"),root,
        generation=3,
        component_version="1.21.5.5.12",
    )

    try:
        writer.write(
            state("four"),root,
            generation=4,
            component_version="1.21.5.5.12",
        )
        raise AssertionError("capacity overflow accepted")
    except BoundedStateHistoryWriterError as exc:
        assert "history_capacity_reached" in str(exc)

    assert sorted(p.name for p in root.iterdir())==[
        "00000001","00000002","00000003","history_index.json"
    ]
    assert not list(root.rglob("*.tmp"))

bad=state("bad")
bad["held_candidates"].append({"x":1})
with tempfile.TemporaryDirectory() as td:
    try:
        writer.write(
            bad,Path(td)/"history",
            generation=1,
            component_version="1.21.5.5.12",
        )
        raise AssertionError("tampered state persisted")
    except BoundedStateHistoryWriterError as exc:
        assert "state_fingerprint_mismatch" in str(exc)

with tempfile.TemporaryDirectory() as td:
    try:
        writer.write(
            state("safe"),Path(td)/"zoeos_integration",
            generation=1,
            component_version="1.21.5.5.12",
        )
        raise AssertionError("source directory accepted")
    except BoundedStateHistoryWriterError as exc:
        assert "history_root_must_be_dedicated" in str(exc)

with tempfile.TemporaryDirectory() as td:
    root=Path(td)/"history"
    writer.write(
        state("one"),root,
        generation=1,
        component_version="1.21.5.5.12",
    )
    index_path=root/"history_index.json"
    index=json.loads(index_path.read_text())
    index["generations"][0]["sha256"]="0"*64
    index_path.write_text(json.dumps(index))
    index["generations"].append(dict(index["generations"][0]))
    index_path.write_text(json.dumps(index))
    try:
        writer.write(
            state("two"),root,
            generation=2,
            component_version="1.21.5.5.12",
        )
        raise AssertionError("duplicate generation index accepted")
    except BoundedStateHistoryWriterError as exc:
        assert "history_index_duplicate_generation" in str(exc)

changed=dict(r1)
changed["promotion_performed"]=True
assert "history_write_receipt_fingerprint_mismatch" in writer.verify_receipt(changed).reasons

false=dict(r1)
false["promotion_performed"]=True
false.pop("history_write_receipt_fingerprint")
false["history_write_receipt_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "promotion_performed_must_be_false" in writer.verify_receipt(false).reasons

print(json.dumps({
    "generation_one_written_atomically":"pass",
    "generation_two_updates_atomic_index":"pass",
    "generation_replay_rejected":"pass",
    "capacity_overflow_fails_closed":"pass",
    "temporary_files_cleaned":"pass",
    "tampered_state_rejected":"pass",
    "source_directory_guard_enforced":"pass",
    "tampered_duplicate_index_rejected":"pass",
    "receipt_tamper_detected":"pass",
    "false_promotion_claim_rejected":"pass"
},indent=2))
