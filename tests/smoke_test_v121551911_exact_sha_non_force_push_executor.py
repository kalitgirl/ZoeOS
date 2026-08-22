import hashlib,json,sys,tempfile,subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.exact_sha_non_force_push_executor import ExactShaNonForcePushExecutor,ExactShaNonForcePushExecutorError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def run(cwd,*args):
 p=subprocess.run(["git",*args],cwd=str(cwd),capture_output=True,text=True); assert p.returncode==0,(args,p.stderr); return p.stdout.strip()
def env():
 td=tempfile.TemporaryDirectory(); root=Path(td.name); remote=root/'remote.git'; work=root/'work'; run(root,'init','--bare',str(remote)); run(root,'clone',str(remote),str(work)); run(work,'config','user.name','Test'); run(work,'config','user.email','test@example.invalid'); run(work,'checkout','-b','agent/test'); (work/'README.md').write_text('base\n'); run(work,'add','README.md'); run(work,'commit','-m','base'); run(work,'push','-u','origin','agent/test'); parent=run(work,'rev-parse','HEAD'); (work/'next.txt').write_text('next\n'); run(work,'add','next.txt'); run(work,'commit','-m','next'); head=run(work,'rev-parse','HEAD'); return td,root,remote,work,parent,head
def prep(commit):
 p={'schema_version':1,'component_version':'1.21.5.5.19.10','record_kind':'commit_verification_push_preparation','commit_execution_fingerprint':'a'*64,'commit_sha':commit,'parent_commit_sha':'b'*40,'branch_name':'agent/test','validation_candidate_sha':commit,'validation_status':'completed','validation_conclusion':'success','validation_run':32079214812,'validation_number':214,'exact_commit_validation_verified':True,'remote_name':'origin','target_branch':'agent/test','push_permitted_next':True,'push_requires_exact_commit_sha':True,'push_requires_no_force':True,'preparation_only':True,'repository_action_performed':False,'push_performed':False,'merge_performed':False,'promotion_performed':False,'dedupe_key':'c'*64}; p['push_preparation_fingerprint']=hashlib.sha256(c(p)).hexdigest(); return p
e=ExactShaNonForcePushExecutor()
td,root,remote,work,parent,head=env()
try:
 r=e.execute(prep(head),work,component_version='1.21.5.5.19.11'); assert e.verify_receipt(r).ok; assert r['remote_head_before_push']==parent and r['remote_head_after_push']==head and r['force_push_performed'] is False
finally: td.cleanup()
td,root,remote,work,parent,head=env()
try:
 run(work,'checkout','HEAD~1')
 try: e.execute(prep(head),work,component_version='1.21.5.5.19.11'); raise AssertionError
 except ExactShaNonForcePushExecutorError as x: assert 'local_head_mismatch' in str(x)
finally: td.cleanup()
td,root,remote,work,parent,head=env()
try:
 other=root/'other'; run(root,'clone',str(remote),str(other)); run(other,'config','user.name','Other'); run(other,'config','user.email','other@example.invalid'); run(other,'checkout','agent/test'); (other/'remote.txt').write_text('remote\n'); run(other,'add','remote.txt'); run(other,'commit','-m','remote'); run(other,'push','origin','agent/test')
 try: e.execute(prep(head),work,component_version='1.21.5.5.19.11'); raise AssertionError
 except ExactShaNonForcePushExecutorError as x: assert 'remote_branch_advanced_or_diverged' in str(x)
finally: td.cleanup()
td,root,remote,work,parent,head=env()
try:
 run(work,'checkout','-b','other')
 try: e.execute(prep(head),work,component_version='1.21.5.5.19.11'); raise AssertionError
 except ExactShaNonForcePushExecutorError as x: assert 'local_branch_mismatch' in str(x)
finally: td.cleanup()
bad=prep('9'*40); bad['push_requires_no_force']=False
assert 'push_preparation_fingerprint_mismatch' in e.verify_preparation(bad).reasons
td,root,remote,work,parent,head=env()
try: r=e.execute(prep(head),work,component_version='1.21.5.5.19.11')
finally: td.cleanup()
changed=dict(r); changed['force_push_performed']=True; assert 'push_execution_fingerprint_mismatch' in e.verify_receipt(changed).reasons
false=dict(r); false['force_push_performed']=True; false.pop('push_execution_fingerprint'); false['push_execution_fingerprint']=hashlib.sha256(c(false)).hexdigest(); assert 'force_push_performed_must_be_false' in e.verify_receipt(false).reasons
promoted=dict(r); promoted['promotion_performed']=True; promoted.pop('push_execution_fingerprint'); promoted['push_execution_fingerprint']=hashlib.sha256(c(promoted)).hexdigest(); assert 'promotion_performed_must_be_false' in e.verify_receipt(promoted).reasons
print(json.dumps({'exact_validated_sha_non_force_push_succeeds':'pass','remote_head_verified_after_push':'pass','local_head_drift_rejected':'pass','remote_advance_or_divergence_rejected':'pass','wrong_local_branch_rejected':'pass','tampered_push_preparation_rejected':'pass','receipt_tamper_detected':'pass','false_force_push_claim_rejected':'pass','false_promotion_claim_rejected':'pass'},indent=2))
