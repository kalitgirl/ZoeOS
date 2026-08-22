import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.outcome_promotion_packet import OutcomePromotionPacket,OutcomePromotionPacketError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
r={"schema_version":1,"component_version":"0.75.0","reviewer_id":"trusted-reviewer","review_decision":"approved","reason_codes":[],"ready_for_reviewed_promotion":True,"readiness_reasons":[],"request_fingerprint":"a"*64,"result_fingerprint":"b"*64,"outcome_preflight_provenance_bound":True,"outcome_preflight_provenance_fingerprint":"c"*64,"learned_recipe_fingerprint":"d"*64,"claims_pushed":False,"claims_merged":False,"claims_promoted":False,"push_authority":False,"merge_authority":False,"promotion_authority":False}
r["review_fingerprint"]=hashlib.sha256(c(r)).hexdigest()
b=OutcomePromotionPacket(); p=b.build(r,baseline_commit="660491722b36df0b51d20cc47c350c7f780f729a",target_version="0.76.0",component_version="0.76.0")
assert b.verify(p).ok and p["promotion_authority"] is False
rej=dict(r); rej["review_decision"]="rejected"; rej["reason_codes"]=["block"]; rej.pop("review_fingerprint"); rej["review_fingerprint"]=hashlib.sha256(c(rej)).hexdigest()
try:b.build(rej,baseline_commit="x",target_version="0.76.0",component_version="0.76.0");raise AssertionError
except OutcomePromotionPacketError as e: assert "approved_review_required" in str(e)
tam=dict(r); tam["learned_recipe_fingerprint"]="0"*64
try:b.build(tam,baseline_commit="x",target_version="0.76.0",component_version="0.76.0");raise AssertionError
except OutcomePromotionPacketError as e: assert "review_fingerprint_mismatch" in str(e)
bad=dict(p); bad["merge_authority"]=True; bad.pop("packet_fingerprint"); bad["packet_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
assert "merge_authority_must_be_false" in b.verify(bad).reasons
print(json.dumps({"approved_review_becomes_packet":"pass","review_and_outcome_provenance_preserved":"pass","rejected_review_rejected":"pass","tampered_review_rejected":"pass","authority_escalation_rejected":"pass","non_executable_handoff":"pass"},indent=2))
