import unittest
import test_adaptive_experiment_strategy as strategy_fixture
from zoeos_integration.experiment_hypotheses import hypothesize
from zoeos_integration.experiment_history import TTL


class HypothesisTests(unittest.TestCase):
    def setUp(self):
        # Reuse the real RC32 memory fixture without inheriting its tests.
        self.fixture = strategy_fixture.StrategyTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.m = self.fixture.m

    def add(self, **kw):
        self.fixture.add(**kw)

    def report(self):
        return hypothesize(self.m, suite=self.fixture.suite, baseline=self.fixture.base)

    def test_empty_and_single_issue_insufficient(self):
        self.assertEqual(self.report()['proposals'], [])
        self.add(kind='failed')
        self.assertEqual(self.report()['state'], 'insufficient_recurring_evidence')

    def test_repeat_same_candidate_distinguished(self):
        self.add(kind='failed'); self.add(kind='failed')
        p=self.report()['proposals'][0]
        self.assertEqual((p['scope'], p['record_count'], p['candidate_count']), ('same_candidate',2,1))
        self.assertEqual(len(p['protocol_sha256s']),2)

    def test_multiple_candidates(self):
        self.add(kind='failed'); self.add(kind='failed',candidate=self.fixture.d)
        p=self.report()['proposals'][0]
        self.assertEqual(p['scope'],'multiple_candidates')
        self.assertIn('zero lost baseline passes',p['acceptance'])

    def test_threshold_and_incomplete_checks(self):
        for kind in ('threshold','threshold','incomplete','incomplete'):
            self.add(kind=kind)
        p={r['issue']:r for r in self.report()['proposals']}
        self.assertIn('acceptance thresholds',p['threshold_not_met']['acceptance'])
        self.assertIn('without errors or skips',p['incomplete_results']['acceptance'])

    def test_later_met_does_not_erase_issue(self):
        self.add(kind='failed'); self.add(kind='failed'); self.add()
        self.assertEqual(self.report()['proposals'][0]['record_count'],2)

    def test_scope_excludes_other_suite_or_baseline(self):
        self.add(kind='failed'); self.add(kind='failed',suite='e'*64)
        self.add(kind='failed',baseline='f'*40)
        self.assertEqual(self.report()['proposals'],[])

    def test_expiry_and_clear(self):
        self.add(kind='failed'); self.add(kind='failed'); self.fixture.now+=TTL
        self.assertEqual(self.report()['proposals'],[])
        self.add(kind='failed'); self.add(kind='failed'); self.m.clear()
        self.assertEqual(self.report()['proposals'],[])

    def test_no_authority_and_read_only(self):
        self.add(kind='failed'); self.add(kind='failed')
        before=self.m.path.read_bytes(); r=self.report()
        for k in ('causality_established','measurements_independently_verified','execution_authorized','promotion_authorized'):
            self.assertFalse(r[k])
        self.assertTrue(r['proposals'][0]['requires_original_results'])
        self.assertEqual(self.m.path.read_bytes(),before)

    def test_invalid_scope(self):
        for suite,base in (('bad',self.fixture.base),(self.fixture.suite,'main')):
            with self.assertRaises(ValueError): hypothesize(self.m,suite=suite,baseline=base)

    def test_order_by_candidate_coverage(self):
        for _ in range(3): self.add(kind='failed')
        self.add(kind='threshold'); self.add(kind='threshold',candidate=self.fixture.d)
        self.assertEqual(self.report()['proposals'][0]['issue'],'threshold_not_met')


if __name__=='__main__': unittest.main()
