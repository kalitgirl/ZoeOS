import hashlib,json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.evolution_guarded_create_only_writer import EvolutionGuardedCreateOnlyWriter,EvolutionGuardedCreateOnlyWriterError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
FILES={"zoeos_integration/new_feature.py":"print('safe')\n","tests/test_new_feature.py":"assert True\n"}
def receipt():
 exact=[{"path":p,"operation":"create","sha256":hashlib.sha256(v.encode()).hexdigest(),"target_absent":True} for p,v in sorted(FILES.items())]
 r={"schema_version":1,"component_version":"1.21.5.5.19.47","record_kind":"zoeos_evolution_exact_file_set_execution_verification","execution_preparation_fingerprint":"a"*64,"candidate_id":"small-reversible-step","exact_file_count":len(exact),"exact_files":exact,"exact_path_set_verified":True,"all_targets_absent":True,"all_content_hashes_match":True,"repository_boundary_verified":True,"required_tests":["smoke","integrity"],"rollback_plan":"remove the newly created files","guarded_writer_permitted_next":True,"verification_only":True,"repository_action_performed":False,"code_modified":False,"project_command_executed":False,"file_write_performed":False,"staging_performed":False,"commit_created":False,"push_performed":False,"merge_performed":False,"promotion_performed":False}
 r["execution_verification_fingerprint"]=hashlib.sha256(c(r)).hexdigest(); return r
g=EvolutionGuardedCreateOnlyWriter()
with tempfile.TemporaryDirectory() as td:
 repo=Path(td); out=g.write(receipt(),repo,FILES,component_version="1.21.5.5.19.48"); assert g.verify_receipt(out).ok
 for p,v in FILES.items(): assert (repo/p).read_text()==v
with tempfile.TemporaryDirectory() as td:
 repo=Path(td)
 try: g.write(receipt(),repo,FILES,component_version="1.21.5.5.19.48",fail_after_writes=1); raise AssertionError
 except EvolutionGuardedCreateOnlyWriterError as e: assert "injected_write_failure" in str(e)
 assert not any((repo/p).exists() for p in FILES)
with tempfile.TemporaryDirectory() as td:
 repo=Path(td); (repo/"tests").mkdir(); (repo/"tests/test_new_feature.py").write_text("occupied\n")
 try: g.write(receipt(),repo,FILES,component_version="1.21.5.5.19.48"); raise AssertionError
 except EvolutionGuardedCreateOnlyWriterError as e: assert "target_already_exists" in str(e)
 assert not (repo/"zoeos_integration/new_feature.py").exists()
with tempfile.TemporaryDirectory() as td:
 bad=dict(FILES); bad["tests/test_new_feature.py"]="changed\n"
 try: g.write(receipt(),td,bad,component_version="1.21.5.5.19.48"); raise AssertionError
 except EvolutionGuardedCreateOnlyWriterError as e: assert "intended_content_hash_mismatch" in str(e)
with tempfile.TemporaryDirectory() as td:
 bad=dict(FILES); bad["extra.py"]="x\n"
 try: g.write(receipt(),td,bad,component_version="1.21.5.5.19.48"); raise AssertionError
 except EvolutionGuardedCreateOnlyWriterError as e: assert "intended_content_path_set_mismatch" in str(e)
with tempfile.TemporaryDirectory() as td:
 bad=receipt(); bad["candidate_id"]="tampered"
 try: g.write(bad,td,FILES,component_version="1.21.5.5.19.48"); raise AssertionError
 except EvolutionGuardedCreateOnlyWriterError as e: assert "execution_verification_fingerprint_mismatch" in str(e)
with tempfile.TemporaryDirectory() as td:
 bad=receipt(); bad["exact_files"][0]["path"]="../escape.py"; bad.pop("execution_verification_fingerprint"); bad["execution_verification_fingerprint"]=hashlib.sha256(c(bad)).hexdigest(); contents={"../escape.py":FILES["tests/test_new_feature.py"],"zoeos_integration/new_feature.py":FILES["zoeos_integration/new_feature.py"]}
 try: g.write(bad,td,contents,component_version="1.21.5.5.19.48"); raise AssertionError
 except EvolutionGuardedCreateOnlyWriterError as e: assert "target_escapes_repository" in str(e)
with tempfile.TemporaryDirectory() as td: out=g.write(receipt(),td,FILES,component_version="1.21.5.5.19.48")
changed=dict(out); changed["written_file_count"]=3; assert "guarded_write_fingerprint_mismatch" in g.verify_receipt(changed).reasons
false=dict(out); false["staging_performed"]=True; false.pop("guarded_write_fingerprint"); false["guarded_write_fingerprint"]=hashlib.sha256(c(false)).hexdigest(); assert "staging_performed_must_be_false" in g.verify_receipt(false).reasons
print(json.dumps({"exact_sealed_file_set_written":"pass","post_write_hashes_verified":"pass","partial_failure_rolls_back_created_files":"pass","existing_target_rejected_before_any_write":"pass","content_hash_drift_rejected":"pass","extra_content_path_rejected":"pass","verification_receipt_tamper_rejected":"pass","repository_escape_rejected":"pass","write_receipt_tamper_detected":"pass","false_staging_claim_rejected":"pass"},indent=2))
