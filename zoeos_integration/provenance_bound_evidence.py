from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json

class ProvenanceBoundEvidenceError(ValueError): pass
@dataclass(frozen=True)
class BoundEvidenceVerification:
 ok:bool; reasons:tuple[str,...]=()
 def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()

class ProvenanceBoundChangeEvidence:
 """Wrap an existing change-evidence builder and add verified recipe lineage."""
 def __init__(self,base_builder,provenance_verifier):
  self.base_builder=base_builder; self.provenance_verifier=provenance_verifier
 @staticmethod
 def _require64(v,reason,reasons):
  if len(str(v or ''))!=64: reasons.append(reason)
 def build(self,preflight_bundle,recipe_provenance,*,baseline_commit,system_version):
  provenance=dict(recipe_provenance or {}); verification=self.provenance_verifier(provenance)
  if not verification.ok: raise ProvenanceBoundEvidenceError('recipe_provenance_invalid:'+','.join(verification.reasons))
  evidence=self.base_builder.build(preflight_bundle,baseline_commit=baseline_commit,system_version=system_version)
  reasons=[]
  pairs=[('baseline_commit','baseline_commit','provenance_baseline_mismatch'),('proposal_id','proposal_id','provenance_proposal_mismatch'),('snapshot_fingerprint','snapshot_fingerprint','provenance_snapshot_mismatch'),('plan_fingerprint','plan_fingerprint','provenance_plan_mismatch')]
  for pk,ek,reason in pairs:
   if str(provenance.get(pk) or '')!=str(evidence.get(ek) or ''): reasons.append(reason)
  if tuple(sorted(provenance.get('touched_files') or []))!=tuple(sorted(evidence.get('touched_files') or [])): reasons.append('provenance_files_mismatch')
  if tuple(sorted(provenance.get('required_tests') or []))!=tuple(sorted(evidence.get('required_tests') or [])): reasons.append('provenance_tests_mismatch')
  for key,reason in [('provenance_fingerprint','provenance_fingerprint_required'),('catalog_fingerprint','catalog_fingerprint_required'),('recipe_fingerprint','recipe_fingerprint_required')]: self._require64(provenance.get(key),reason,reasons)
  if reasons: raise ProvenanceBoundEvidenceError('|'.join(dict.fromkeys(reasons)))
  bound=dict(evidence); bound.update({'recipe_provenance_bound':True,'recipe_provenance_fingerprint':provenance['provenance_fingerprint'],'recipe_catalog_fingerprint':provenance['catalog_fingerprint'],'recipe_fingerprint':provenance['recipe_fingerprint']})
  bound.pop('evidence_fingerprint',None); bound['evidence_fingerprint']=_h(_c(bound)); return bound
 @staticmethod
 def verify_bound(evidence,base_verifier):
  e=dict(evidence or {}); reasons=[]
  if e.get('recipe_provenance_bound') is not True: reasons.append('recipe_provenance_bound_required')
  for key in ('recipe_provenance_fingerprint','recipe_catalog_fingerprint','recipe_fingerprint'):
   if len(str(e.get(key) or ''))!=64: reasons.append(key+'_required')
  base=base_verifier(e)
  reasons.extend(base.reasons)
  return BoundEvidenceVerification(not reasons,tuple(dict.fromkeys(reasons)))
