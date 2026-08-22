import hashlib,json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.verified_history_extension import VerifiedHistoryExtension,VerifiedHistoryExtensionError

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def make_state(tag):
    s={"schema_version":1,"stable_lineage":[{"tag":tag}],"failed_learning":[],"held_candidates":[]}
    s["state_fingerprint"]=hashlib.sha256(c(s)).hexdigest(); return s
def add_generation(root,generation,tag):
    d=root/f"{generation:08d}"; d.mkdir(parents=True)
    state=make_state(tag)
    artifact={"schema_version":1,"component_version":"1.21.5.5.12","artifact_kind":"zoeos_runtime_state","generation":generation,
              "state":state,"source_state_fingerprint":state["state_fingerprint"],"atomic_replace_required":True,
              "checksum_verification_required":True,"source_code_mutation_allowed":False,"repository_action_allowed":False}
    raw=(json.dumps(artifact,sort_keys=True,indent=2)+"\n").encode(); path=d/"zoeos_runtime_state.json"; path.write_bytes(raw)
    return {"generation":generation,"path":str(path.relative_to(root)),"sha256":hashlib.sha256(raw).hexdigest(),"state_fingerprint":state["state_fingerprint"]}
def write_index(root,items):
    index={"schema_version":1,"max_generations":16,"generation_count":len(items),"latest_generation":max(x["generation"] for x in items),
           "generations":items,"source_code_mutation_allowed":False,"repository_action_allowed":False}
    m=dict(index); index["index_fingerprint"]=hashlib.sha256(c(m)).hexdigest(); (root/"history_index.json").write_text(json.dumps(index,indent=2))

checker=VerifiedHistoryExtension()
with tempfile.TemporaryDirectory() as td:
    root=Path(td); items=[add_generation(root,1,"one"),add_generation(root,2,"two")]; write_index(root,items)
    p=checker.prepare_extension(root,next_generation=3,component_version="1.21.5.5.13")
    assert checker.verify(p).ok and p["verified_generation_count"]==2 and p["next_generation"]==3
with tempfile.TemporaryDirectory() as td:
    root=Path(td); items=[add_generation(root,1,"one"),add_generation(root,2,"two")]; write_index(root,items)
    old=root/items[0]["path"]; old.write_bytes(old.read_bytes()+b" ")
    try: checker.prepare_extension(root,next_generation=3,component_version="1.21.5.5.13"); raise AssertionError
    except VerifiedHistoryExtensionError as e: assert "indexed_state_checksum_mismatch" in str(e)
with tempfile.TemporaryDirectory() as td:
    root=Path(td); items=[add_generation(root,1,"one"),add_generation(root,2,"two")]
    path=root/items[0]["path"]; artifact=json.loads(path.read_text()); artifact["state"]["stable_lineage"][0]["tag"]="tampered"
    raw=(json.dumps(artifact,sort_keys=True,indent=2)+"\n").encode(); path.write_bytes(raw); items[0]["sha256"]=hashlib.sha256(raw).hexdigest(); write_index(root,items)
    try: checker.prepare_extension(root,next_generation=3,component_version="1.21.5.5.13"); raise AssertionError
    except VerifiedHistoryExtensionError as e: assert "state_fingerprint_mismatch" in str(e)
with tempfile.TemporaryDirectory() as td:
    root=Path(td)/"history"; root.mkdir(); items=[add_generation(root,1,"one")]; items[0]["path"]="../outside/zoeos_runtime_state.json"; write_index(root,items)
    try: checker.prepare_extension(root,next_generation=2,component_version="1.21.5.5.13"); raise AssertionError
    except VerifiedHistoryExtensionError as e: assert "indexed_path_escape" in str(e)
with tempfile.TemporaryDirectory() as td:
    root=Path(td); a=add_generation(root,1,"one"); write_index(root,[a,dict(a)])
    try: checker.prepare_extension(root,next_generation=2,component_version="1.21.5.5.13"); raise AssertionError
    except VerifiedHistoryExtensionError as e: assert "history_index_duplicate_generation" in str(e)
with tempfile.TemporaryDirectory() as td:
    root=Path(td); items=[add_generation(root,1,"one"),add_generation(root,2,"two")]; write_index(root,items)
    try: checker.prepare_extension(root,next_generation=2,component_version="1.21.5.5.13"); raise AssertionError
    except VerifiedHistoryExtensionError as e: assert "next_generation_must_increase" in str(e)
with tempfile.TemporaryDirectory() as td:
    root=Path(td); items=[add_generation(root,1,"one"),add_generation(root,2,"two")]; write_index(root,items)
    p1=checker.prepare_extension(root,next_generation=3,component_version="1.21.5.5.13"); p2=checker.prepare_extension(root,next_generation=3,component_version="1.21.5.5.13")
    assert p1["history_extension_fingerprint"]==p2["history_extension_fingerprint"]
changed=dict(p1); changed["promotion_performed"]=True
assert "history_extension_fingerprint_mismatch" in checker.verify(changed).reasons
false=dict(p1); false["promotion_performed"]=True; false.pop("history_extension_fingerprint"); false["history_extension_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "promotion_performed_must_be_false" in checker.verify(false).reasons
print(json.dumps({"all_indexed_generations_verified_before_extension":"pass","byte_tampered_older_generation_rejected":"pass","resealed_checksum_with_state_tamper_rejected":"pass","indexed_path_escape_rejected":"pass","duplicate_generation_rejected":"pass","non_increasing_generation_rejected":"pass","preparation_is_deterministic":"pass","decision_tamper_detected":"pass","false_promotion_claim_rejected":"pass"},indent=2))
