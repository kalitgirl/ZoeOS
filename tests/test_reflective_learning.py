import unittest
from datetime import datetime, timezone
from zoeos_integration.reflective_learning import compare, reflection, DAY
from zoeos_integration.experience_memory import summarize

PIVOT=1800000000
NOW=PIVOT+15*DAY


def stamp(t):
    return datetime.fromtimestamp(t,timezone.utc).isoformat()


def receipt(n,state,offset):
    t=stamp(PIVOT+offset)
    return dict(execution_id=f'exec_{n:032x}',skill_id='animation',status=state,
                preflight_ready=state!='blocked',started=state!='blocked',
                succeeded=state=='succeeded',created_at=t,completed_at=t,
                blockers=['health_check_not_passing'] if state=='blocked' else [],
                error_class='TimeoutError' if state=='failed' else None)


class ReflectionTests(unittest.TestCase):
    def compare(self,rows,**kwargs):
        return compare(rows,'animation',stamp(PIVOT),now=NOW,**kwargs)

    def test_improvement(self):
        rows=[receipt(i,'failed',-100) for i in range(20)]+[receipt(i+20,'succeeded',100) for i in range(20)]
        result=self.compare(rows)
        self.assertEqual(result['state'],'observed_improvement')
        self.assertEqual(result['difference'],1)
        self.assertFalse(result['causal_effect_established'])
        self.assertFalse(result['promotion_authorized'])

    def test_regression(self):
        rows=[receipt(i,'succeeded',-100) for i in range(20)]+[receipt(i+20,'failed',100) for i in range(20)]
        self.assertEqual(self.compare(rows)['state'],'observed_regression')

    def test_small_sample(self):
        self.assertEqual(self.compare([receipt(1,'failed',-100),receipt(2,'succeeded',100)])['state'],'insufficient_evidence')

    def test_equal_results(self):
        rows=[receipt(i,'succeeded',-100) for i in range(20)]+[receipt(i+20,'succeeded',100) for i in range(20)]
        self.assertEqual(self.compare(rows)['state'],'inconclusive')

    def test_incomplete_window(self):
        self.assertEqual(compare([],'animation',stamp(PIVOT),now=PIVOT+DAY)['state'],'post_window_incomplete')

    def test_duplicate_pending_cross_window(self):
        before=receipt(1,'succeeded',-100)
        rows=[before,before,receipt(2,'pending',-100),receipt(2,'succeeded',100),receipt(3,'pending',100)]
        r=self.compare(rows)
        self.assertEqual(r['before']['closed_attempts'],1)
        self.assertEqual(r['after']['closed_attempts'],0)
        self.assertEqual(r['after']['pending'],1)
        self.assertEqual(r['excluded_cross_window_attempts'],1)

    def test_reflection_uses_recurring_issues(self):
        report=summarize([receipt(1,'failed',100),receipt(2,'failed',100)],['animation'],now=NOW)
        r=reflection(report)
        self.assertEqual(r['state'],'proposals_available')
        self.assertEqual(r['proposals'][0]['issue'],'TimeoutError')
        self.assertTrue(r['proposals'][0]['approval_required'])

    def test_no_evidence_and_truncation(self):
        self.assertEqual(reflection({'skills':[]})['state'],'insufficient_recurring_evidence')
        self.assertEqual(reflection({'truncated':True})['state'],'incomplete_evidence')
        self.assertEqual(self.compare([None]*20001)['state'],'incomplete_evidence')

    def test_invalid_policy(self):
        with self.assertRaises(ValueError): self.compare([],days=0)
        with self.assertRaises(ValueError): self.compare([],min_attempts=1)


if __name__=='__main__': unittest.main()
