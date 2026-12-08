import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from zoeos_integration.conversation_memory import Memory
from zoeos_integration.adaptive_experiment_strategy import triage
from zoeos_integration.experiment_history import TTL


class StrategyTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.now=200*86400
        self.root=Path(temp.name)/'memory'
        self.m=Memory(self.root,clock=lambda:self.now)
        self.suite='a'*64; self.base='b'*40; self.c='c'*40; self.d='d'*40
        self.seq=0

    def add(self,candidate=None,kind='met',suite=None,baseline=None):
        self.seq+=1
        p=dict(schema_version=1,experiment_id=f'run{self.seq}',suite_sha256=suite or self.suite,
               baseline_revision=baseline or self.base,candidate_revision=candidate or self.c,
               cases=[f'c{i}' for i in range(10)],min_gain_bps=1000,min_candidate_bps=8000)
        a={k:'pass' if i<7 else 'fail' for i,k in enumerate(p['cases'])}
        b={**a,'c7':'pass'}
        if kind=='failed': b['c0']='fail'
        if kind=='incomplete': b['c9']='skip'
        if kind=='threshold': b=a.copy()
        raw=json.dumps(p).encode(); pin=hashlib.sha256(raw).hexdigest()
        common=dict(schema_version=1,protocol_sha256=pin,suite_sha256=p['suite_sha256'])
        self.m.record_experiment(raw,json.dumps({**common,'revision':p['baseline_revision'],'cases':a}).encode(),
            json.dumps({**common,'revision':p['candidate_revision'],'cases':b}).encode(),expected_protocol_sha256=pin)

    def view(self,candidates=None):
        return triage(self.m,suite=self.suite,baseline=self.base,candidates=candidates if candidates is not None else [self.c,self.d])

    def test_no_history_not_quality_ranking(self):
        r=self.view(); self.assertEqual(len(r['groups']['no_retained_comparison']),2)
        self.assertIsNone(r['recommended_candidate'])
        for k in ('measurements_independently_verified','quality_ranking_established','execution_authorized','promotion_authorized'):
            self.assertFalse(r[k])

    def test_failure_and_alternative(self):
        self.add(kind='failed'); r=self.view()['groups']
        self.assertEqual(r['prior_failure'][0]['candidate_revision'],self.c)
        self.assertEqual(r['no_retained_comparison'][0]['candidate_revision'],self.d)

    def test_later_positive_does_not_erase_failure(self):
        self.add(kind='threshold'); self.add(); r=self.view()['groups']['prior_failure'][0]
        self.assertEqual((r['failed_records'],r['criteria_met_records']),(1,1))
        self.assertEqual(len(r['protocol_sha256s']),2)

    def test_incomplete_conservative_even_after_met(self):
        self.add(kind='incomplete'); self.add()
        self.assertEqual(len(self.view()['groups']['incomplete_history']),1)

    def test_prior_criteria_met_requires_reproduction(self):
        self.add(); r=self.view()['groups']['criteria_previously_reported'][0]
        self.assertIn('Independently reproduce',r['next_check'])

    def test_exact_scope(self):
        self.add(kind='failed',suite='e'*64); self.add(kind='failed',baseline='f'*40)
        self.assertEqual(len(self.view()['groups']['no_retained_comparison']),2)

    def test_reject_invalid_candidates(self):
        for c in ([],[self.base],[self.c,self.c],['main'],['f'*40]*17,None):
            if c is None:
                with self.assertRaises(ValueError): triage(self.m,suite=self.suite,baseline=self.base,candidates=c)
            else:
                with self.assertRaises(ValueError): self.view(c)
        with self.assertRaises(ValueError): triage(self.m,suite='bad',baseline=self.base,candidates=[self.c])

    def test_expiry_and_clear(self):
        self.add(kind='failed'); self.now+=TTL
        self.assertEqual(len(self.view()['groups']['no_retained_comparison']),2)
        self.add(); self.m.clear(); self.assertEqual(len(self.view()['groups']['no_retained_comparison']),2)

    def test_read_only_detached_and_restart(self):
        self.add(); before=self.m.path.read_bytes(); r=self.view(); r['groups'].clear()
        self.m=Memory(self.root,clock=lambda:self.now)
        self.assertEqual(len(self.view()['groups']['criteria_previously_reported']),1)
        self.assertEqual(self.m.path.read_bytes(),before)

    def test_input_order_within_group(self):
        self.assertEqual([r['candidate_revision'] for r in self.view([self.d,self.c])['groups']['no_retained_comparison']],[self.d,self.c])


if __name__=='__main__': unittest.main()
