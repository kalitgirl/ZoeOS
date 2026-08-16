from dataclasses import dataclass,asdict
import hashlib,json,re
from .review_bound_fix_hypothesis_approval import ReviewBoundFixHypothesisApproval
class TrustedFixHypothesisDetailError(ValueError): pass
@dataclass(frozen=True)
class Verification:
 ok:bool
 reasons:tuple[str,...]=()
 def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _sha(v): return hashlib.sha256(v).hexdigest()
class TrustedFixHypothesisDetail:
 SAFE=re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,119}$")
 @staticmethod
 def _catalog(c):
  c=dict(c or {}); rs=[]; fp=str(c.get("catalog_fingerprint") or ""); m=dict(c); m.pop("catalog_fingerprint",None)
  if c.get("schema_version")!=1: rs.append("catalog_schema_version")
  if len(fp)!=64: rs.append("catalog_fingerprint_missing")
  elif _sha(_c(m))!=fp: rs.append("catalog_fingerprint_mismatch")
  if not isinstance(c.get("entries"),dict) or not c.get("entries"): rs.append("catalog_entries_required")
  for k in ("commands_allowed","file_scope_allowed","write_actions_allowed","patches_allowed"):
   if c.get(k) is not False: rs.append(k+"_must_be_false")
  return rs
 def build(self,binding,catalog,*,component_version):
  b=dict(binding or {}); c=dict(catalog or {}); rs=list(ReviewBoundFixHypothesisApproval.verify(b).reasons)+self._catalog(c)
  if b.get("decision")!="approved": rs.append("review_decision_must_be_approved")
  if b.get("approved_for_hypothesis_detail_preparation") is not True: rs.append("hypothesis_detail_approval_required")
  finding=str(b.get("finding_id") or "").strip()
  if not self.SAFE.fullmatch(finding): rs.append("unsafe_finding_id")
  entry=dict((c.get("entries") or {}).get(finding) or {})
  if not entry: rs.append("trusted_hypothesis_mapping_required")
  if not str(component_version or '').strip(): rs.append("component_version_required")
  rs=tuple(dict.fromkeys(rs))
  if rs: raise TrustedFixHypothesisDetailError('|'.join(rs))
  for k in ("commands","touched_files","patches","write_actions"):
   if entry.get(k): raise TrustedFixHypothesisDetailError('trusted_entry_'+k+'_must_be_empty')
  for k in ("hypothesis_id","hypothesis_statement","rationale"):
   if not str(entry.get(k) or '').strip(): raise TrustedFixHypothesisDetailError(k+'_required')
  if not entry.get("validation_questions"): raise TrustedFixHypothesisDetailError("validation_questions_required")
  if not entry.get("invalidating_evidence"): raise TrustedFixHypothesisDetailError("invalidating_evidence_required")
  d={"schema_version":1,"component_version":str(component_version),"source":"review_bound_fix_hypothesis_approval","review_binding_fingerprint":b["review_binding_fingerprint"],"planner_fingerprint":b["planner_fingerprint"],"summary_fingerprint":b["summary_fingerprint"],"proposal_fingerprint":b["proposal_fingerprint"],"proposal_id":b["proposal_id"],"finding_id":finding,"distinct_result_count":int(b["distinct_result_count"]),"trusted_hypothesis_catalog_fingerprint":c["catalog_fingerprint"],"hypothesis_id":entry["hypothesis_id"],"hypothesis_statement":entry["hypothesis_statement"],"rationale":entry["rationale"],"validation_questions":list(entry["validation_questions"]),"invalidating_evidence":list(entry["invalidating_evidence"]),"detail_kind":"reviewable_fix_hypothesis_detail","detail_only":True,"required_review":True,"advisory_only":True,"commands":[],"touched_files":[],"patches":[],"write_actions":[],"executable":False,"review_required_before_any_file_scope":True,"review_required_before_any_code_change":True,"execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False,"claims_modified_code":False,"claims_executed":False,"claims_staged":False,"claims_pushed":False,"claims_merged":False,"claims_promoted":False}
  d["hypothesis_detail_fingerprint"]=_sha(_c(d)); return d
 @staticmethod
 def verify(d):
  d=dict(d or {}); rs=[]; fp=str(d.get("hypothesis_detail_fingerprint") or ""); m=dict(d); m.pop("hypothesis_detail_fingerprint",None)
  if d.get("schema_version")!=1: rs.append("schema_version")
  if len(fp)!=64: rs.append("hypothesis_detail_fingerprint_missing")
  elif _sha(_c(m))!=fp: rs.append("hypothesis_detail_fingerprint_mismatch")
  for k in ("review_binding_fingerprint","planner_fingerprint","summary_fingerprint","proposal_fingerprint","trusted_hypothesis_catalog_fingerprint"):
   if len(str(d.get(k) or ""))!=64: rs.append(k+"_required")
  if d.get("detail_only") is not True: rs.append("detail_only_required")
  if d.get("required_review") is not True: rs.append("required_review_must_be_true")
  if d.get("advisory_only") is not True: rs.append("advisory_only_must_be_true")
  if d.get("executable") is not False: rs.append("executable_must_be_false")
  for k in ("commands","touched_files","patches","write_actions"):
   if d.get(k): rs.append(k+"_must_be_empty")
  if not d.get("validation_questions"): rs.append("validation_questions_required")
  if not d.get("invalidating_evidence"): rs.append("invalidating_evidence_required")
  for k in ("execution_authority","staging_authority","push_authority","merge_authority","promotion_authority","claims_modified_code","claims_executed","claims_staged","claims_pushed","claims_merged","claims_promoted"):
   if d.get(k) is not False: rs.append(k+"_must_be_false")
  return Verification(not rs,tuple(dict.fromkeys(rs)))
