import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.promotion_planner_bridge import PromotionAwareNextStepPlanner

class Verification:
    def __init__(self,ok=True,reason=None,bad_line=None):
        self.ok=ok;self.reason=reason;self.bad_line=bad_line

class Advisor:
    def __init__(self,recommendations=None,verification=None):
        self.recommendations=list(recommendations or [])
        self.verification=verification or Verification(True)
    def verify_integrity(self): return self.verification
    def recommend(self): return list(self.recommendations)

class Base:
    def __init__(self,recommended,alternatives=None):
        self.recommended=dict(recommended);self.alternatives=list(alternatives or [])
    def propose(self):
        return {"state":{"control_files_ok":True},"recommended":dict(self.recommended),"alternatives":[dict(x) for x in self.alternatives]}

def p(pid,score,source,executable=False):
    return {"proposal_id":pid,"title":pid,"reason":"test","risk":"low","success_condition":"passes","required_inputs":[],"blocked_by":[],"score":score,"executable":executable,"source":source}

promotion=p("harden_promotion_release_not_observed",95,"verified_promotion_history",True)

r=PromotionAwareNextStepPlanner(Base(p("static_safe_step",80,"static")),Advisor([promotion])).propose()
assert r["recommended"]["proposal_id"]=="harden_promotion_release_not_observed"
assert r["recommended"]["executable"] is False and r["recommended"]["advisory_only"] is True

for source,pid in [
    ("verified_execution_learning","execution_fix"),
    ("verified_preflight_learning","preflight_fix"),
    ("release_validation_history","release_fix"),
    ("control_plane","repair_control_files"),
]:
    r=PromotionAwareNextStepPlanner(Base(p(pid,90,source)),Advisor([promotion])).propose()
    assert r["recommended"]["proposal_id"]==pid
    assert any(x["proposal_id"]=="harden_promotion_release_not_observed" for x in r["alternatives"])

bad=Advisor([promotion],Verification(False,"record_hash_mismatch",2))
r=PromotionAwareNextStepPlanner(Base(p("static_safe_step",80,"static")),bad).propose()
assert r["recommended"]["proposal_id"]=="static_safe_step"
assert r["state"]["promotion_history_status"]=="corrupt"
assert "record_hash_mismatch" in r["state"]["promotion_history_error"]

r=PromotionAwareNextStepPlanner(
    Base(p("static_safe_step",80,"static"),[p("other_static",75,"static")]),
    Advisor([])
).propose()
assert r["recommended"]["proposal_id"]=="static_safe_step"
assert [x["proposal_id"] for x in r["alternatives"]]==["other_static"]

print(json.dumps({
 "promotion_history_can_replace_static_fallback":"pass",
 "promotion_recommendation_forced_non_executable":"pass",
 "execution_learning_priority_preserved":"pass",
 "preflight_learning_priority_preserved":"pass",
 "release_validation_priority_preserved":"pass",
 "control_plane_priority_preserved":"pass",
 "corrupt_history_ignored":"pass",
 "no_history_behavior_preserved":"pass"
},indent=2))
