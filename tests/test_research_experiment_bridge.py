import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from zoeos_integration.conversation_memory import Memory, DAY
from zoeos_integration.research_experiment_bridge import benchmark, propose, MAX_BYTES


class ResearchExperimentTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.now=200*DAY
        self.memory=Memory(Path(tmp.name)/'memory',clock=lambda:self.now)

    def snapshot(self, **changes):
        row=dict(schema_version=1,capability='animation',suite_id='motion-v1',revision='a'*40,
                 observed_at=self.now,passed=6,total=10,target=0.9,importance=2)
        row.update(changes)
        return json.dumps(row).encode()

    def add(self, stance='supports', at=None, claim='motion', url='https://example.org/paper'):
        self.memory.research_command(f'add {claim} {self.now if at is None else at} {stance} {url} Owner supplied excerpt')

    def plan(self, **changes):
        return propose(self.memory,'motion',self.snapshot(**changes))

    def test_uses_existing_planner_and_fingerprints(self):
        self.add(); raw=self.snapshot(); r=propose(self.memory,'motion',raw)
        self.assertEqual(r['state'],'proposed_for_review')
        self.assertEqual(r['experiments'][0]['priority'],0.6)
        self.assertEqual(r['experiments'][0]['capability'],'animation')
        self.assertEqual(r['experiments'][0]['status'],'proposed')
        self.assertEqual(r['benchmark']['snapshot_sha256'],hashlib.sha256(raw).hexdigest())
        self.assertEqual(r['sources'][0]['excerpt_sha256'],hashlib.sha256(b'Owner supplied excerpt').hexdigest())
        for key in ('benchmark_independently_verified','source_claim_verified','execution_authorized','promotion_authorized'):
            self.assertFalse(r[key])
        self.assertTrue(r['approval_required'])

    def test_missing_and_unrelated_claims(self):
        self.add(claim='voice')
        self.assertEqual(self.plan()['state'],'no_retained_evidence')
        self.assertEqual(self.plan()['experiments'],[])

    def test_conflict_even_if_older(self):
        self.add(stance='contradicts',at=self.now-60*DAY); self.add()
        r=self.plan()
        self.assertEqual(r['state'],'conflicting_or_contradicting_evidence')
        self.assertEqual(len(r['sources']),2); self.assertEqual(r['experiments'],[])

    def test_contradiction_alone(self):
        self.add(stance='contradicts')
        self.assertEqual(self.plan()['state'],'conflicting_or_contradicting_evidence')

    def test_no_fresh_support(self):
        self.add(at=self.now-30*DAY); self.add(stance='unclear')
        self.assertEqual(self.plan()['state'],'no_recent_supporting_observation')
        self.add(at=self.now-30*DAY+1)
        self.assertEqual(self.plan()['state'],'proposed_for_review')

    def test_no_positive_gap(self):
        self.add()
        self.assertEqual(self.plan(target=0.6)['state'],'no_positive_gap')
        self.assertEqual(self.plan(passed=10)['experiments'],[])

    def test_benchmark_strict_schema(self):
        for bad in ({'total':9},{'passed':True},{'passed':11},{'target':float('nan')},
                    {'importance':float('inf')},{'revision':'main'},{'observed_at':self.now+1},
                    {'observed_at':self.now-30*DAY},{'verified':True},{'schema_version':True},
                    {'capability':'../../file'},{'suite_id':'invalid suite'}):
            with self.subTest(bad=bad), self.assertRaises(ValueError): self.plan(**bad)

    def test_benchmark_bounded_json(self):
        for raw in (b'',b' '* (MAX_BYTES+1),b'{"schema_version":1,"schema_version":1}',b'[]',b'{bad'):
            with self.assertRaises(ValueError): benchmark(raw,self.now)
        with self.assertRaises(ValueError): benchmark(self.snapshot(),True)

    def test_no_mutation_or_raw_excerpt_in_report(self):
        self.add(); before=self.memory.path.read_bytes(); r=self.plan()
        self.assertEqual(self.memory.path.read_bytes(),before)
        self.assertNotIn('Owner supplied excerpt',str(r))
        self.assertEqual(self.memory.inventory()['facts'],[])

    def test_forgetting_removes_proposal_source(self):
        self.add(); self.memory.research_command('forget motion CONFIRM')
        self.assertEqual(self.plan()['state'],'no_retained_evidence')

    def test_latest_supporting_source_selected(self):
        self.add(at=self.now-2,url='https://old.example/paper'); self.add()
        self.assertEqual(self.plan()['experiments'][0]['source_url'],'https://example.org/paper')

    def test_clear_removes_proposal_source(self):
        self.add(); self.memory.clear()
        self.assertEqual(self.plan()['state'],'no_retained_evidence')


if __name__=='__main__': unittest.main()
