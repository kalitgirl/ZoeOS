import unittest
from types import SimpleNamespace
from zoeos_integration.predictive_readiness import anticipate, inspect_binding

READY={"ready":True,"blockers":[]}

def history(success=8, failed=2, blocked=0, pending=0, **extra):
    return {"skills":[{"skill":"animation","recent_outcomes":{"succeeded":success,"failed":failed,"blocked":blocked,"pending":pending},
                      "recurring_issues":[{"code":"TimeoutError","count":failed}] if failed>=2 else []}],**extra}


class PredictiveTests(unittest.TestCase):
    def test_current_blocker_overrides_success(self):
        result=anticipate("animation",{"ready":False,"blockers":["permission_missing:private"]},history(100,0))
        self.assertEqual(result["state"],"currently_blocked")
        self.assertEqual(result["current_blockers"],["permission_missing"])
        self.assertFalse(result["execution_authorized"])
        self.assertNotIn("private",str(result))

    def test_historical_fraction(self):
        result=anticipate("animation",READY,history())
        self.assertEqual(result["state"],"recurring_obstacles")
        self.assertEqual(result["historical_problem_fraction"],.2)
        self.assertEqual(result["closed_attempts"],10)
        self.assertLess(result["historical_wilson_95"][0],.2)
        self.assertGreater(result["historical_wilson_95"][1],.2)
        self.assertFalse(result["prediction_calibrated"])

    def test_pending_not_closed(self):
        result=anticipate("animation",READY,history(8,2,pending=30))
        self.assertEqual(result["closed_attempts"],10)
        self.assertEqual(result["historical_pending"],30)
        self.assertIn("pending_receipt",[x["code"] for x in result["suggested_checks"]])

    def test_small_sample(self):
        result=anticipate("animation",READY,history(1,2))
        self.assertEqual(result["state"],"insufficient_history")
        self.assertIsNone(result["historical_problem_fraction"])

    def test_incomplete_history(self):
        for h in (None,history(truncated=True),history(conflicting_attempts=1),history(ignored_records=1)):
            result=anticipate("animation",READY,h)
            self.assertFalse(result["history_available"])
            self.assertIsNone(result["historical_problem_fraction"])

    def test_no_observed_issues_not_guarantee(self):
        result=anticipate("animation",READY,history(10,0))
        self.assertEqual(result["state"],"no_recurring_obstacles_observed")
        self.assertGreater(result["historical_wilson_95"][1],0)
        self.assertFalse(result["execution_authorized"])

    def test_missing_executor(self):
        session=SimpleNamespace(bindings={},registry={"animation":object()})
        r=inspect_binding(session,"animation",history())
        self.assertEqual(r["current_blockers"],["executor_not_connected"])

    def test_same_permissions_and_health_as_execution(self):
        seen=[]
        def preflight(skill,**kwargs):
            seen.append((skill,kwargs))
            return {"ready":False,"blockers":["health_check_not_passing"]}
        session=SimpleNamespace(bindings={"animation":SimpleNamespace(permissions={"files.read"},healthy=lambda:False)},
                                registry={"animation":object()},orchestrator=SimpleNamespace(preflight_skill=preflight))
        result=inspect_binding(session,"animation",history())
        self.assertEqual(seen,[("animation",{"granted_permissions":{"files.read"},"healthy_skills":set()})])
        self.assertEqual(result["state"],"currently_blocked")

    def test_invalid_preflight_fails_closed(self):
        for p in (None,{},{"ready":True,"blockers":["health_check_not_passing"]},{"ready":True,"blockers":None}):
            self.assertFalse(anticipate("animation",p)["current_preflight_ready"])


if __name__=="__main__":
    unittest.main()
