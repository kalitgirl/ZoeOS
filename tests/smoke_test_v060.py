import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.change_plan import ChangePlan,ChangePlanValidator
from zoeos_integration.next_step_planner import NextStepPlanner
v=ChangePlanValidator()
safe=ChangePlan("safe",["zoeos_integration/change_plan.py","tests/smoke_test_v060.py","README.md","CHANGE_PLAN_POLICY.json"],["tests/smoke_test_v050.py","tests/smoke_test_v060.py"],reason="scope gate",success_condition="unsafe plans rejected")
assert v.validate(safe).accepted
for bad in ["../other_repo/file.py","/tmp/file.py",".env"]:
    assert not v.validate(ChangePlan("bad",[bad],["tests/x.py"],reason="negative",success_condition="reject")).accepted
assert not v.validate(ChangePlan("cmd",["zoeos_integration/change_plan.py"],["tests/x.py"],commands=["echo bad"],reason="negative",success_condition="reject")).accepted
assert not v.validate(ChangePlan("large",[f"zoeos_integration/f{i}.py" for i in range(21)],["tests/x.py"],reason="negative",success_condition="reject")).accepted
assert "recommended" in NextStepPlanner(Path(__file__).resolve().parents[1]).propose()
print(json.dumps({"v06_change_plan":"pass","v06_negative_scope":"pass"},indent=2))
