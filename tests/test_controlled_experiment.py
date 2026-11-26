import hashlib
import json
import unittest
from zoeos_integration.controlled_experiment import compare, protocol, MAX_BYTES


def encode(x):
    return json.dumps(x, sort_keys=True).encode()


class ControlledExperimentTests(unittest.TestCase):
    def setUp(self):
        self.p = dict(schema_version=1, experiment_id='rig-check', suite_sha256='a'*64,
                      baseline_revision='b'*40, candidate_revision='c'*40,
                      cases=[f'case{i}' for i in range(10)], min_gain_bps=1000,
                      min_candidate_bps=8000)
        self.a = {k: 'pass' if i < 7 else 'fail' for i,k in enumerate(self.p['cases'])}
        self.b = {**self.a, 'case7': 'pass'}

    def inputs(self):
        raw = encode(self.p)
        pin = hashlib.sha256(raw).hexdigest()
        common = dict(schema_version=1, protocol_sha256=pin, suite_sha256=self.p['suite_sha256'])
        return raw, {**common,'revision':self.p['baseline_revision'],'cases':self.a}, {**common,'revision':self.p['candidate_revision'],'cases':self.b}, pin

    def run_compare(self):
        p,a,b,pin = self.inputs()
        return compare(p,encode(a),encode(b),expected_protocol_sha256=pin)

    def test_exact_gain_and_no_authority(self):
        r = self.run_compare()
        self.assertEqual(r['state'],'criteria_met_for_review')
        self.assertEqual(r['gain_bps'],1000)
        self.assertEqual(r['improved_cases'],['case7'])
        for k in ('measurements_independently_verified','preregistration_time_verified','promotion_authorized','execution_authorized'):
            self.assertFalse(r[k])

    def test_regression_despite_net_gain(self):
        self.b.update(case0='fail',case8='pass',case9='pass')
        r=self.run_compare()
        self.assertEqual(r['state'],'regression_detected')
        self.assertEqual(r['regressed_cases'],['case0'])
        self.assertGreater(r['net_gain_cases'],0)

    def test_incomplete_not_pass(self):
        for state in ('skip','error'):
            self.b['case9']=state
            self.assertEqual(self.run_compare()['state'],'incomplete_results')
        self.b['case9']='fail'; self.a['case9']='error'
        self.assertEqual(self.run_compare()['incomplete_cases'],['case9'])

    def test_gain_threshold(self):
        self.p['min_gain_bps']=1001
        self.assertEqual(self.run_compare()['state'],'threshold_not_met')

    def test_absolute_threshold(self):
        self.p['min_candidate_bps']=8001
        self.assertEqual(self.run_compare()['state'],'threshold_not_met')

    def test_pin_mismatch(self):
        p,a,b,pin=self.inputs()
        with self.assertRaises(ValueError): compare(p+b' ',encode(a),encode(b),expected_protocol_sha256=pin)

    def test_mismatched_result_bindings(self):
        p,a,b,pin=self.inputs()
        for change in ({'suite_sha256':'d'*64},{'protocol_sha256':'e'*64},{'revision':'b'*40},{'schema_version':True}):
            with self.assertRaises(ValueError): compare(p,encode(a),encode({**b,**change}),expected_protocol_sha256=pin)

    def test_missing_extra_and_invalid_cases(self):
        p,a,b,pin=self.inputs()
        for cases in ({k:v for k,v in self.b.items() if k!='case1'}, {**self.b,'extra':'pass'}, {**self.b,'case1':True}):
            with self.assertRaises(ValueError): compare(p,encode(a),encode({**b,'cases':cases}),expected_protocol_sha256=pin)

    def test_invalid_protocol(self):
        for change in ({'cases':['case0']*10},{'cases':self.p['cases'][:9]}, {'min_gain_bps':True}, {'candidate_revision':'b'*40}, {'extra':1}):
            with self.assertRaises(ValueError): protocol(encode({**self.p,**change}))

    def test_duplicate_and_oversized_json(self):
        for raw in (b'{"schema_version":1,"schema_version":1}',b' '* (MAX_BYTES+1),b'[]'):
            with self.assertRaises(ValueError): protocol(raw)

    def test_exact_result_hashes_and_no_mutation(self):
        p,a,b,pin=self.inputs(); ar=encode(a); br=encode(b)
        r=compare(p,ar,br,expected_protocol_sha256=pin)
        self.assertEqual(r['baseline_sha256'],hashlib.sha256(ar).hexdigest())
        self.assertEqual(r['candidate_sha256'],hashlib.sha256(br).hexdigest())
        self.assertEqual(encode(a),ar); self.assertEqual(encode(b),br)

    def test_no_gain_not_success(self):
        self.b=self.a.copy()
        self.assertEqual(self.run_compare()['state'],'threshold_not_met')


if __name__=='__main__': unittest.main()
