import hashlib,json,sys,tempfile,subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.evolution_staging_preparation_verifier import EvolutionStagingPreparationVerifier,EvolutionStagingPreparationVerifierError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def run(repo,*args):
 p=subprocess.run(["git",*args],cwd=str(repo),capture_output=True,text=True); assert p.returncode==0,(args,p.stderr); return p.stdout.strip()
FILES={"zoeos_integration/new_feature.py":"print('safe')\n","tests/test_new_feature.py":"assert True\n"}
def init_repo():
 td=tempfile.TemporaryDirectory(); repo=Path(td.name); run(repo,"init"); run(repo,"config","user.name","Test User"); run(repo,"config","user.email","test@example.invalid"); (repo/"README.md").write_text("base\n"); run(repo,"add","README.md"); run(repo,"commit","-m","base")
 for path,content in FILES.items(): target=repo/path; target.parent.mkdir(parents=True,exist_ok=True); target.write_text(content)
 return td,repo
def receipt():
 files=[{"path":p,"operation":"create","sha256":hashlib.sha256(v.encode()).hexdigest(),"post_write_hash_verified":True} for p,v in sorted(FILES.items())]
 r={"schema_version":1,"component_version":"1.21.5.5.19.48","record_kind":"zoeos_evolution_guarded_create_only_write_receipt","execution_verification_fingerprint":"a"*64,"candidate_id":"small-reversible-step","written_file_count":len(files),"written_files":files,"exact_path_set_written":True,"pre_write_target_absence_reverified":True,"pre_write_content_hashes_reverified":True,"post_write_content_hashes_verified":True,"rollback_on_partial_failure_enabled":True,"required_tests":["smoke","integrity"],"rollback_plan":"remove files","file_write_performed":True,"staging_permitted_next":True,"repository_action_performed":False,"project_command_executed":False,"staging_performed":False,"commit_created":False,"push_performed":False,"merge_performed":False,"promotion_performed":False}; r["guarded_write_fingerprint"]=hashlib.sha256(c(r)).hexdigest(); return r
g=EvolutionStagingPreparationVerifier()
td,repo=init_repo()
try:
 a=g.verify(receipt(),repo,component_version="1.21.5.5.19.49"); assert g.verify_authorization(a).ok; assert a["staging_performed"] is False
finally: td.cleanup()
td,repo=init_repo()
try:
 a1=g.verify(receipt(),repo,component_version="1.21.5.5.19.49"); a2=g.verify(receipt(),repo,component_version="1.21.5.5.19.49"); assert a1["staging_preparation_fingerprint"]==a2["staging_preparation_fingerprint"]
finally: td.cleanup()
td,repo=init_repo()
try:
 (repo/"extra.py").write_text("x\n")
 try: g.verify(receipt(),repo,component_version="1.21.5.5.19.49"); raise AssertionError
 except EvolutionStagingPreparationVerifierError as e: assert "untracked_path_set_mismatch" in str(e)
finally: td.cleanup()
td,repo=init_repo()
try:
 (repo/"zoeos_integration/new_feature.py").write_text("drift\n")
 try: g.verify(receipt(),repo,component_version="1.21.5.5.19.49"); raise AssertionError
 except EvolutionStagingPreparationVerifierError as e: assert "written_target_hash_mismatch" in str(e)
finally: td.cleanup()
td,repo=init_repo()
try:
 (repo/"README.md").write_text("changed\n")
 try: g.verify(receipt(),repo,component_version="1.21.5.5.19.49"); raise AssertionError
 except EvolutionStagingPreparationVerifierError as e: assert "tracked_working_tree_must_be_clean" in str(e)
finally: td.cleanup()
td,repo=init_repo()
try:
 (repo/"README.md").write_text("staged change\n")
 run(repo,"add","README.md")
 try: g.verify(receipt(),repo,component_version="1.21.5.5.19.49"); raise AssertionError
 except EvolutionStagingPreparationVerifierError as e: assert "index_must_be_clean" in str(e)
finally: td.cleanup()
td,repo=init_repo()
try:
 bad=receipt(); bad["candidate_id"]="tampered"
 try: g.verify(bad,repo,component_version="1.21.5.5.19.49"); raise AssertionError
 except EvolutionStagingPreparationVerifierError as e: assert "guarded_write_fingerprint_mismatch" in str(e)
finally: td.cleanup()
with tempfile.TemporaryDirectory() as td:
 try: g.verify(receipt(),td,component_version="1.21.5.5.19.49"); raise AssertionError
 except EvolutionStagingPreparationVerifierError as e: assert "git_repository_required" in str(e)
td,repo=init_repo()
try: auth=g.verify(receipt(),repo,component_version="1.21.5.5.19.49")
finally: td.cleanup()
changed=dict(auth); changed["staging_authorized_next"]=False; assert "staging_preparation_fingerprint_mismatch" in g.verify_authorization(changed).reasons
false=dict(auth); false["staging_performed"]=True; false.pop("staging_preparation_fingerprint"); false["staging_preparation_fingerprint"]=hashlib.sha256(c(false)).hexdigest(); assert "staging_performed_must_be_false" in g.verify_authorization(false).reasons
print(json.dumps({"exact_written_set_authorized_for_staging":"pass","deterministic_authorization":"pass","extra_untracked_path_rejected":"pass","written_hash_drift_rejected":"pass","tracked_working_tree_drift_rejected":"pass","dirty_index_rejected":"pass","write_receipt_tamper_rejected":"pass","non_git_repository_rejected":"pass","authorization_tamper_detected":"pass","false_staging_claim_rejected":"pass"},indent=2))
