import hashlib,json,sys,tempfile,subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.inherited_lineage_staging_bound_commit_executor import InheritedLineageStagingBoundCommitExecutor,InheritedLineageStagingBoundCommitExecutorError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def run(repo,*args):
    p=subprocess.run(["git",*args],cwd=str(repo),capture_output=True,text=True); assert p.returncode==0,(args,p.stderr); return p.stdout.strip()
A='zoeos_integration/new_alpha.py'; B='tests/test_new_alpha.py'; CA=b'alpha\n'; CB=b'beta\n'; HA=hashlib.sha256(CA).hexdigest(); HB=hashlib.sha256(CB).hexdigest()
def init_repo():
    td=tempfile.TemporaryDirectory(); repo=Path(td.name); run(repo,'init'); run(repo,'config','user.name','Test User'); run(repo,'config','user.email','test@example.invalid'); (repo/'README.md').write_text('base\n'); run(repo,'add','README.md'); run(repo,'commit','-m','base'); (repo/A).parent.mkdir(parents=True); (repo/B).parent.mkdir(parents=True); (repo/A).write_bytes(CA); (repo/B).write_bytes(CB); run(repo,'add','--',A,B); return td,repo
def receipt(source='verified_merge_commit',inherited='verified_merge_commit'):
    present=inherited is not None
    r={'schema_version':1,'component_version':'1.21.5.5.19.38','record_kind':'inherited_lineage_exact_set_staging_execution_receipt','commit_preparation_fingerprint':'a'*64,'file_write_execution_fingerprint':'b'*64,'branch_name':'agent/example','selected_parent_sha':'79a8a7c6fb6afd334ffdbff823fcff35d4dd2ba2','selected_source_kind':source,'selected_source_rank':1 if source=='verified_merge_commit' else 0,'selected_has_inherited_lineage':present,'selected_inherited_source_kind':inherited,'selected_inherited_source_rank':None if inherited is None else (1 if inherited=='verified_merge_commit' else 0),'selected_inherited_source_identity_preserved':None if inherited is None else True,'current_source_identity_preserved_through_staging':True,'inherited_source_identity_preserved_through_staging':None if inherited is None else True,'inherited_lineage_remained_integrity_only':True,'staged_count':2,'staged_paths':[A,B],'staged_hashes':{A:HA,B:HB},'index_was_clean_before_staging':True,'working_tree_hashes_verified_before_staging':True,'exact_path_set_staged':True,'staged_blob_hashes_verified':True,'staging_performed':True,'commit_created':False,'push_performed':False,'merge_performed':False,'promotion_performed':False}
    r['staging_execution_fingerprint']=hashlib.sha256(c(r)).hexdigest(); return r
e=InheritedLineageStagingBoundCommitExecutor()
td,repo=init_repo()
try:
    out=e.execute(receipt(),repo,commit_message='add inherited-lineage staging-bound commit executor',component_version='1.21.5.5.19.39'); assert e.verify_receipt(out).ok; assert out['selected_inherited_source_kind']=='verified_merge_commit'; assert out['inherited_source_identity_preserved_through_commit'] is True; assert out['commit_created'] is True; assert out['push_performed'] is False
finally: td.cleanup()
td,repo=init_repo()
try: assert e.verify_receipt(e.execute(receipt('verified_candidate',None),repo,commit_message='candidate commit',component_version='1.21.5.5.19.39')).ok
finally: td.cleanup()
td,repo=init_repo()
try: assert e.verify_receipt(e.execute(receipt('verified_merge_commit','verified_candidate'),repo,commit_message='inherited candidate commit',component_version='1.21.5.5.19.39')).ok
finally: td.cleanup()
td,repo=init_repo()
try:
    (repo/'extra.txt').write_text('extra\n'); run(repo,'add','extra.txt')
    try: e.execute(receipt(),repo,commit_message='x',component_version='1.21.5.5.19.39'); raise AssertionError
    except InheritedLineageStagingBoundCommitExecutorError as exc: assert 'staged_path_set_mismatch' in str(exc)
finally: td.cleanup()
td,repo=init_repo()
try:
    (repo/A).write_text('changed\n'); run(repo,'add',A)
    try: e.execute(receipt(),repo,commit_message='x',component_version='1.21.5.5.19.39'); raise AssertionError
    except InheritedLineageStagingBoundCommitExecutorError as exc: assert 'staged_blob_hash_mismatch' in str(exc)
finally: td.cleanup()
for field in ('selected_source_rank','selected_inherited_source_rank'):
    td,repo=init_repo()
    try:
        bad=receipt(); bad[field]=0
        try: e.execute(bad,repo,commit_message='x',component_version='1.21.5.5.19.39'); raise AssertionError
        except InheritedLineageStagingBoundCommitExecutorError as exc: assert 'staging_execution_fingerprint_mismatch' in str(exc)
    finally: td.cleanup()
with tempfile.TemporaryDirectory() as td:
    try: e.execute(receipt(),td,commit_message='x',component_version='1.21.5.5.19.39'); raise AssertionError
    except InheritedLineageStagingBoundCommitExecutorError as exc: assert 'git_repository_required' in str(exc)
td,repo=init_repo()
try: out=e.execute(receipt(),repo,commit_message='commit',component_version='1.21.5.5.19.39')
finally: td.cleanup()
changed=dict(out); changed['selected_inherited_source_kind']='verified_candidate'; assert 'commit_execution_fingerprint_mismatch' in e.verify_receipt(changed).reasons
false=dict(out); false['push_performed']=True; false.pop('commit_execution_fingerprint'); false['commit_execution_fingerprint']=hashlib.sha256(c(false)).hexdigest(); assert 'push_performed_must_be_false' in e.verify_receipt(false).reasons
promoted=dict(out); promoted['promotion_performed']=True; promoted.pop('commit_execution_fingerprint'); promoted['commit_execution_fingerprint']=hashlib.sha256(c(promoted)).hexdigest(); assert 'promotion_performed_must_be_false' in e.verify_receipt(promoted).reasons
print(json.dumps({'exact_staged_set_committed':'pass','current_source_identity_preserved':'pass','inherited_merge_lineage_preserved':'pass','inherited_candidate_lineage_preserved':'pass','non_inherited_candidate_supported':'pass','extra_staged_path_rejected':'pass','staged_hash_drift_rejected':'pass','current_source_rank_tamper_rejected':'pass','inherited_source_rank_tamper_rejected':'pass','non_repository_rejected':'pass','receipt_tamper_detected':'pass','false_push_claim_rejected':'pass','false_promotion_claim_rejected':'pass'},indent=2))
