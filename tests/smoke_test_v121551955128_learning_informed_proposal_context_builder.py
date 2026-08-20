import hashlib, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from zoeos_integration.learning_informed_proposal_context_builder import LearningInformedProposalContextBuilder, LearningInformedProposalContextBuilderError

def c(v): return json.dumps(v, sort_keys=True, separators=(",", ":")).encode()

def state(clean=True, protected=False):
    s={"schema_version":1,"component_version":"x","record_kind":"zoeos_verified_self_state_snapshot","repository_path":"/tmp/repo","head_sha":"a"*40,"current_branch":"main" if protected else "agent/evolution","protected_branch":protected,"staged_paths":[] if clean else ["x.py"],"tracked_dirty_paths":[],"untracked_paths":[],"clean_repository":clean,"remotes":{"origin":"x"},"project_command_executed":False,"repository_action_performed":False,"network_action_performed":False,"code_modified":False,"push_performed":False,"merge_performed":False,"promotion_performed":False,"self_inspection_ready":True,"next_safe_step":"x"}
    s["self_state_fingerprint"]=hashlib.sha256(c(s)).hexdigest(); return s

def learning(success=3, failure=1):
    s={"schema_version":1,"component_version":"x","record_kind":"zoeos_verified_evolution_learning_summary","entry_count":success+failure,"success_count":success,"failure_count":failure,"reusable_rules":["require tests","prefer reversible changes"],"source_entry_fingerprints":["1"*64],"next_step_guidance":"x","learning_only":True,"code_modified":False,"repository_action_performed":False,"network_action_performed":False,"project_command_executed":False}
    s["learning_summary_fingerprint"]=hashlib.sha256(c(s)).hexdigest(); return s

g=LearningInformedProposalContextBuilder()
x=g.build(state(), learning(), component_version="1.21.5.5.19.55.12.8")
assert g.verify(x).ok
assert x["new_proposal_permitted"] is True and x["proposal_posture"]=="conservative"
assert x["historical_failure_rate"]==0.25

y=g.build(state(clean=False), learning(), component_version="1.21.5.5.19.55.12.8")
assert y["new_proposal_permitted"] is False and "dirty_repository" in y["blockers"]

z=g.build(state(protected=True), learning(), component_version="1.21.5.5.19.55.12.8")
assert z["new_proposal_permitted"] is False and "protected_branch" in z["blockers"]

low=g.build(state(), learning(9,1), component_version="1.21.5.5.19.55.12.8")
assert low["proposal_posture"]=="normal"

x2=g.build(state(), learning(), component_version="1.21.5.5.19.55.12.8")
assert x2["proposal_context_fingerprint"]==x["proposal_context_fingerprint"]

bad=state(); bad["current_branch"]="tampered"
try:
    g.build(bad, learning(), component_version="1.21.5.5.19.55.12.8"); raise AssertionError
except LearningInformedProposalContextBuilderError as e:
    assert "self_state_fingerprint_mismatch" in str(e)

bad=learning(); bad["failure_count"]=99
try:
    g.build(state(), bad, component_version="1.21.5.5.19.55.12.8"); raise AssertionError
except LearningInformedProposalContextBuilderError as e:
    assert "learning_summary_fingerprint_mismatch" in str(e)

tam=dict(x); tam["execution_authorized"]=True
assert "proposal_context_fingerprint_mismatch" in g.verify(tam).reasons

print(json.dumps({"clean_state_learning_context_built":"pass","dirty_repository_blocks_proposal":"pass","protected_branch_blocks_proposal":"pass","historical_failure_rate_changes_posture":"pass","deterministic_context_fingerprint":"pass","self_state_tamper_rejected":"pass","learning_summary_tamper_rejected":"pass","context_tamper_detected":"pass"}, indent=2))
