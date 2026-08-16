import hashlib,json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.change_evidence_bundle import ChangeEvidenceBundle,ChangeEvidenceError
from zoeos_integration.outcome_provenance_change_evidence import OutcomeProvenanceChangeEvidence,OutcomeProvenanceEvidenceError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
root=Path(tempfile.mkdtemp()); legacy=ChangeEvidenceBundle(root); b=OutcomeProvenanceChangeEvidence(root)
plan={"proposal_id":"sealed-1","title":"Hardening","touched_files":["tests/x.py","zoeos_integration/x.py"],"required_tests":["compile","smoke"],"snapshot_fingerprint":"a"*64}; pf=legacy.plan_fingerprint(plan)
bundle={"snapshot":{"fingerprint":"a"*64},"plan":plan,"report":{"ready_to_stage":True,"snapshot_fingerprint":"a"*64,"plan_fingerprint":pf}}
le=legacy.build(bundle,baseline_commit="b"*40,system_version="0.70.0")
p={"schema_version":1,"component_version":"0.69.0","original_learned_proposal_id":"learned-1","learned_recipe_fingerprint":"c"*64,"learned_failure_key":"promotion_release_not_observed","sealed_recipe_proposal_id":"sealed-1","catalog_fingerprint":"d"*64,"sealed_recipe_fingerprint":"e"*64,"snapshot_fingerprint":"a"*64,"plan_fingerprint":pf,"touched_files":["tests/x.py","zoeos_integration/x.py"],"required_tests":["compile","smoke"],"preflight_ready_to_stage":True,"execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False}; p["provenance_fingerprint"]=hashlib.sha256(c(p)).hexdigest()
e=b.build(bundle,p,baseline_commit="b"*40,system_version="0.70.0"); assert b.verify(e).ok
for k,v in le.items():
    if k!="evidence_fingerprint": assert e[k]==v
assert e["outcome_preflight_provenance_bound"] is True
blocked=json.loads(json.dumps(bundle)); blocked["report"]["ready_to_stage"]=False
try: b.build(blocked,p,baseline_commit="b"*40,system_version="0.70.0"); raise AssertionError
except ChangeEvidenceError as x: assert "preflight_not_ready" in str(x)
for field,value,reason in [("snapshot_fingerprint","f"*64,"provenance_snapshot_mismatch"),("plan_fingerprint","1"*64,"provenance_plan_mismatch"),("sealed_recipe_proposal_id","other","provenance_proposal_id_mismatch")]:
    q=dict(p); q[field]=value; q.pop("provenance_fingerprint"); q["provenance_fingerprint"]=hashlib.sha256(c(q)).hexdigest()
    try: b.build(bundle,q,baseline_commit="b"*40,system_version="0.70.0"); raise AssertionError
    except OutcomeProvenanceEvidenceError as x: assert reason in str(x)
tam=dict(p); tam["learned_failure_key"]="evil"
try: b.build(bundle,tam,baseline_commit="b"*40,system_version="0.70.0"); raise AssertionError
except OutcomeProvenanceEvidenceError as x: assert "provenance_fingerprint_mismatch" in str(x)
changed=dict(e); changed["learned_failure_key"]="evil"; assert "evidence_fingerprint_mismatch" in b.verify(changed).reasons
auth=dict(e); auth["execution_authority"]=True; auth.pop("evidence_fingerprint"); auth["evidence_fingerprint"]=hashlib.sha256(c(auth)).hexdigest(); assert "execution_authority_must_be_false" in b.verify(auth).reasons
print(json.dumps({"legacy_evidence_behavior_preserved":"pass","provenance_bound_evidence_created":"pass","legacy_preflight_failure_authoritative":"pass","snapshot_drift_rejected":"pass","plan_drift_rejected":"pass","proposal_drift_rejected":"pass","tampered_provenance_rejected":"pass","evidence_tamper_detected":"pass","authority_escalation_rejected":"pass"},indent=2))
