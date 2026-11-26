import unittest
from zoeos_integration.evidence_gaps import inspect, guidance, DAY

NOW = 100 * DAY


def check(query, **kw):
    return inspect(query, now=NOW, **kw)


def objective(state='waiting'):
    return {'objectives': [{'id':'rig','title':'Validate rig','priority':4,'state':state,
                            'waiting_for':['art'] if state=='waiting' else []}], 'diagnostics':[]}


class EvidenceGapTests(unittest.TestCase):
    def test_current_information_requires_current_source(self):
        for query in ('What is the latest version?', 'Current status of the rig', 'Price as of today'):
            r = check(query)
            self.assertIn('current_source_missing', r['issues'])
            self.assertFalse(r['current_source_verified'])

    def test_ordinary_request_has_no_findings_not_verification(self):
        r = check('Explain how a rig works')
        self.assertEqual(r['status'], 'no_findings')
        self.assertFalse(r['factual_accuracy_verified'])
        self.assertFalse(r['execution_authorized'])
        self.assertEqual(guidance(r), '')

    def test_unavailable_and_empty_memory_are_distinct(self):
        q = 'Do you remember our project?'
        self.assertEqual(check(q)['issues'], ['memory_context_unavailable'])
        self.assertEqual(check(q, recalled={'facts':[], 'turns':[]})['issues'], ['no_retained_match'])

    def test_valid_observation_is_not_verified_fact(self):
        r = check('What did we decide?', recalled={'facts':[{'text':'Rig first', 'last':NOW-60}]})
        self.assertEqual(r['retained_observations'], 1)
        self.assertEqual(r['issues'], [])
        self.assertFalse(r['factual_accuracy_verified'])

    def test_older_observations_are_not_current(self):
        r = check('Latest rig update', recalled={'facts':[{'text':'Rig first','last':NOW-30*DAY}]})
        self.assertEqual(r['issues'], ['current_source_missing','older_observations_only'])
        self.assertIn('observation times',guidance(r))

    def test_recent_observation_does_not_verify_current_source(self):
        r = check('Latest rig update', recalled={'facts':[{'text':'Rig first','last':NOW-30*DAY}],
                                                    'turns':[{'user':'Rig update','at':NOW-1}]})
        self.assertEqual(r['issues'], ['current_source_missing'])
        self.assertEqual(r['retained_observations'], 2)

    def test_objective_evidence_not_authority(self):
        r = check('Rig progress', objectives=objective())
        self.assertEqual(r['issues'], ['owner_reported_objective','unfinished_prerequisite'])
        self.assertFalse(r['execution_authorized'])
        self.assertEqual(check('Rig progress',objectives=objective('owner_completed'))['issues'],['owner_reported_objective'])

    def test_malformed_future_and_nonfinite_observations_ignored(self):
        rows = [None, {'text':'x','last':True}, {'text':'x','last':NOW+1}, {'text':'x','last':float('nan')},
                {'text':'x','last':float('inf')}, {'text':'','last':NOW}]
        r = check('Do you remember?',recalled={'facts':rows,'turns':None})
        self.assertEqual(r['issues'], ['no_retained_match'])
        self.assertEqual(r['retained_observations'],0)

    def test_report_bounded_no_raw_content_or_mutation(self):
        facts = [{'text':'private wording','last':NOW} for _ in range(20)]
        r = check('Latest update',recalled={'facts':facts}, objectives=objective())
        self.assertEqual(r['retained_observations'],6)
        self.assertNotIn('private wording',str(r)+guidance(r))
        self.assertEqual(len(facts),20)
        self.assertNotIn('rig',str(r))

    def test_invalid_query_and_clock(self):
        for value in ('',None,'x'*4001):
            with self.assertRaises(ValueError): check(value)
        for now in (True,float('inf'),-1,10**400):
            with self.assertRaises(ValueError): inspect('hello',now=now)


if __name__=='__main__': unittest.main()
