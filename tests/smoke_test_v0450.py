import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.provenance_bound_evidence import ProvenanceBoundChangeEvidence,ProvenanceBoundEvidenceError
class V:
 def __init__(self,ok=True,reasons=()): self.ok=ok; self.reasons=tuple(reasons)
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
class Base:
 def build(self,preflight_bundle,*,baseline_commit,system_version):
  p=preflight_bundle['plan']; e={'schema_version':1,'system_version':system_version,'baseline_commit':baseline_commit,'proposal_id':p['proposal_id'],'snapshot_fingerprint':preflight_bundle['snapshot']['fingerprint'],'plan_fingerprint':preflight_bundle['report']['plan_fingerprint'],'touched_files':sorted(p['touched_files']),'required_tests':sorted(p['required_tests']),'preflight_ready_to_stage':True,'execution_authority':False,'claims_executed':False,'claims_promoted':False};e['evidence_fingerprint']=hashlib.sha256(c(e)).hexdigest();return e
 @staticmethod
 def verify(e):
  e=dict(e);x=e.get('evidence_fingerprint');m=dict(e);m.pop('evidence_fingerprint',None);reasons=[]
  if hashlib.sha256(c(m)).hexdigest()!=x: reasons.append('evidence_fingerprint_mismatch')
  if e.get('execution_authority') is not False: reasons.append('execution_authority_must_be_false')
  return V(not reasons,reasons)
def prov_verify(r):
 m=dict(r);x=m.pop('provenance_fingerprint',None);reasons=[]
 if hashlib.sha256(c(m)).hexdigest()!=x:reasons.append('provenance_fingerprint_mismatch')
 for k in ('execution_authority','staging_authority','push_authority','merge_authority','promotion_authority'):
  if r.get(k) is not False: reasons.append(k+'_must_be_false')
 return V(not reasons,reasons)
plan={'proposal_id':'hard','touched_files':['tests/x.py','zoeos_integration/x.py'],'required_tests':['compile','smoke']};pre={'snapshot':{'fingerprint':'a'*64},'plan':plan,'report':{'plan_fingerprint':'b'*64}}
prov={'baseline_commit':'768ece14c5a6e83cec6b6922455b6062b5c7a7af','proposal_id':'hard','snapshot_fingerprint':'a'*64,'plan_fingerprint':'b'*64,'touched_files':sorted(plan['touched_files']),'required_tests':sorted(plan['required_tests']),'catalog_fingerprint':'c'*64,'recipe_fingerprint':'d'*64,'execution_authority':False,'staging_authority':False,'push_authority':False,'merge_authority':False,'promotion_authority':False};prov['provenance_fingerprint']=hashlib.sha256(c(prov)).hexdigest()
w=ProvenanceBoundChangeEvidence(Base(),prov_verify);bound=w.build(pre,prov,baseline_commit=prov['baseline_commit'],system_version='0.45.0');assert bound['recipe_provenance_bound'] is True and w.verify_bound(bound,Base.verify).ok
legacy=Base().build(pre,baseline_commit=prov['baseline_commit'],system_version='0.45.0');assert 'recipe_provenance_bound' not in legacy and Base.verify(legacy).ok
bad=json.loads(json.dumps(prov));bad['catalog_fingerprint']='e'*64
try:w.build(pre,bad,baseline_commit=prov['baseline_commit'],system_version='0.45.0');raise AssertionError
except ProvenanceBoundEvidenceError as e: assert 'recipe_provenance_invalid:provenance_fingerprint_mismatch' in str(e)
for k,v,reason in [('baseline_commit','f'*40,'provenance_baseline_mismatch'),('proposal_id','other','provenance_proposal_mismatch'),('snapshot_fingerprint','f'*64,'provenance_snapshot_mismatch'),('plan_fingerprint','f'*64,'provenance_plan_mismatch')]:
 bad=json.loads(json.dumps(prov));bad[k]=v;m=dict(bad);m.pop('provenance_fingerprint');bad['provenance_fingerprint']=hashlib.sha256(c(m)).hexdigest()
 try:w.build(pre,bad,baseline_commit=prov['baseline_commit'],system_version='0.45.0');raise AssertionError
 except ProvenanceBoundEvidenceError as e: assert reason in str(e)
bad=dict(bound);bad['recipe_fingerprint']='0'*64;assert 'evidence_fingerprint_mismatch' in w.verify_bound(bad,Base.verify).reasons
false=dict(legacy);false['recipe_provenance_bound']=True;m=dict(false);m.pop('evidence_fingerprint');false['evidence_fingerprint']=hashlib.sha256(c(m)).hexdigest();v=w.verify_bound(false,Base.verify);assert not v.ok and 'recipe_provenance_fingerprint_required' in v.reasons
print(json.dumps({'provenance_bound_wrapper_passes':'pass','legacy_builder_unchanged':'pass','tampered_provenance_rejected':'pass','baseline_mismatch_rejected':'pass','proposal_mismatch_rejected':'pass','snapshot_mismatch_rejected':'pass','plan_mismatch_rejected':'pass','bound_evidence_tamper_detected':'pass','false_bound_claim_rejected':'pass'},indent=2))
