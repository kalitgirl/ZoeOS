import unittest
from zoeos_integration.response_assessment import assess, review_message, MAX_REPLY


def packet(state='waiting'):
    return {'objectives':[{'id':'animation','title':'Test animation','priority':5,'state':state,
                           'waiting_for':['rig'] if state=='waiting' else []}], 'diagnostics':[]}


class ResponseAssessmentTests(unittest.TestCase):
    def test_no_findings_not_verification(self):
        r=assess('I suggest testing the animation first.')
        self.assertEqual(r['status'],'no_findings')
        self.assertFalse(r['factual_accuracy_verified']); self.assertFalse(r['execution_authorized'])

    def test_unverified_execution_claim(self):
        text='I ran the tests. Everything looks good.'
        r=assess(text)
        self.assertEqual(r['issues'],['possible_unverified_action_claim'])
        self.assertTrue(review_message(text,r).startswith('Review needed:'))
        self.assertTrue(review_message(text,r).endswith(text))

    def test_future_negative_and_questions_do_not_flag(self):
        for text in ('I will run the tests.','I did not run the tests.','I ran the tests?','You ran the tests.'):
            self.assertEqual(assess(text)['issues'],[])

    def test_quotes_and_fenced_code(self):
        for text in ('> I ran the tests.','“I ran the tests.”','```\nI ran the tests.\n```','~~~text\nI ran the tests.\n~~~'):
            self.assertEqual(assess(text)['issues'],[])

    def test_waiting_objective_conflict(self):
        for text in ('Objective animation is complete.','Objective animation is ready for review.'):
            self.assertIn('possible_objective_conflict',assess(text,packet())['issues'])

    def test_matching_owner_state_is_not_verification(self):
        r=assess('Objective animation is completed.',packet('owner_completed'))
        self.assertEqual(r['issues'],[]); self.assertFalse(r['factual_accuracy_verified'])

    def test_unknown_objectives_not_inferred(self):
        self.assertEqual(assess('Objective rig is complete.',packet())['issues'],[])
        self.assertEqual(assess('Objective animation is complete.')['issues'],[])

    def test_invalid_context_not_used(self):
        self.assertEqual(assess('Objective animation is complete.',dict(packet(),execute=True))['issues'],[])

    def test_multiple_flags_are_bounded_and_no_raw_text(self):
        r=assess('I ran the tests. I ran the tests. Objective animation is complete.',packet())
        self.assertEqual(r['issues'],['possible_unverified_action_claim','possible_objective_conflict'])
        self.assertNotIn('animation',str(r))

    def test_empty_and_oversized(self):
        for value in (None,'','  '):
            r=assess(value); self.assertEqual(r['issues'],['empty_response'])
            self.assertIn('no usable reply',review_message(value,r))
        self.assertEqual(assess('x'*(MAX_REPLY+1))['issues'],['assessment_limit'])


if __name__=='__main__': unittest.main()
