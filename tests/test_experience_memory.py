import unittest
from datetime import datetime, timezone
from zoeos_integration.experience_memory import DAY, summarize, hints

NOW=1800000000


def receipt(n, state, age=0, skill='animation', **extra):
    at=datetime.fromtimestamp(NOW-age,timezone.utc).isoformat()
    return dict(execution_id=f'exec_{n:032x}',skill_id=skill,status=state,
                preflight_ready=state!='blocked',started=state!='blocked',
                succeeded=state=='succeeded',created_at=at,completed_at=at,
                blockers=[],error_class=None,**extra)


class ExperienceTests(unittest.TestCase):
    def report(self,rows):
        return summarize(rows,{'animation','voicegen'},now=NOW)

    def test_distinct_outcomes(self):
        r=self.report([receipt(1,'succeeded'),receipt(2,'pending'),receipt(3,'blocked'),receipt(4,'failed')])
        self.assertEqual(r['skills'][0]['outcomes'],{'succeeded':1,'pending':1,'blocked':1,'failed':1})
        self.assertEqual(hints(r),[])

    def test_duplicate_receipt_does_not_reinforce(self):
        row=receipt(1,'succeeded')
        self.assertEqual(self.report([row]*5)['skills'][0]['outcomes'],{'succeeded':1})

    def test_pending_resolves_once(self):
        r=self.report([receipt(1,'pending',age=10),receipt(1,'succeeded')])
        self.assertEqual(r['skills'][0]['outcomes'],{'succeeded':1})

    def test_conflicting_terminal_outcomes_excluded(self):
        r=self.report([receipt(1,'succeeded'),receipt(1,'failed')])
        self.assertEqual(r['skills'],[])
        self.assertEqual(r['conflicting_attempts'],1)

    def test_time_windows(self):
        r=self.report([receipt(1,'succeeded',age=181*DAY),receipt(2,'succeeded',age=31*DAY),receipt(3,'succeeded')])
        self.assertEqual(r['skills'][0]['outcomes'],{'succeeded':2})
        self.assertEqual(r['skills'][0]['recent_outcomes'],{'succeeded':1})
        self.assertEqual(hints(r),[])

    def test_recurring_issue_sanitized(self):
        rows=[dict(receipt(i,'blocked'),blockers=['permission_missing:private-token','permission_missing:other']) for i in (1,2)]
        r=self.report(rows)
        self.assertEqual(hints(r),[{'kind':'recent_recurring_issue','key':'animation/permission_missing','count':2,'advisory_only':True}])
        self.assertNotIn('private-token',str(r))

    def test_success_is_historical_advice(self):
        r=self.report([receipt(1,'succeeded'),receipt(2,'succeeded')])
        self.assertEqual(hints(r)[0]['kind'],'recent_reported_success')
        self.assertTrue(hints(r)[0]['advisory_only'])

    def test_invalid_receipts(self):
        r=self.report([dict(receipt(1,'succeeded'),succeeded=False),receipt(2,'succeeded',skill='unregistered'),dict(receipt(3,'succeeded'),completed_at='bad'),dict(receipt(4,'succeeded'),status=[]),dict(receipt(5,'succeeded'),skill_id=[])])
        self.assertEqual(r['skills'],[])
        self.assertEqual(r['ignored_records'],5)

    def test_skill_specific_issues(self):
        r=self.report([dict(receipt(1,'failed'),error_class='TimeoutError'),dict(receipt(2,'failed',skill='voicegen'),error_class='TimeoutError')])
        self.assertEqual(hints(r),[])


if __name__=='__main__': unittest.main()
