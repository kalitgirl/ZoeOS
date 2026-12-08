import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zoeos_integration.conversation_memory import Memory
from zoeos_integration.experiment_history import TTL, validate


class HistoryTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/'memory'; self.now=200*86400
        self.m=self.reopen()
        self.p=dict(schema_version=1,experiment_id='rig',suite_sha256='a'*64,
                    baseline_revision='b'*40,candidate_revision='c'*40,
                    cases=[f'c{i}' for i in range(10)],min_gain_bps=1000,min_candidate_bps=8000)
        self.a={k:'pass' if i<7 else 'fail' for i,k in enumerate(self.p['cases'])}
        self.b={**self.a,'c7':'pass'}

    def reopen(self):
        return Memory(self.root,clock=lambda:self.now)

    def add(self):
        raw=json.dumps(self.p).encode(); pin=hashlib.sha256(raw).hexdigest()
        common=dict(schema_version=1,protocol_sha256=pin,suite_sha256=self.p['suite_sha256'])
        a=json.dumps({**common,'revision':self.p['baseline_revision'],'cases':self.a}).encode()
        b=json.dumps({**common,'revision':self.p['candidate_revision'],'cases':self.b}).encode()
        return self.m.record_experiment(raw,a,b,expected_protocol_sha256=pin)

    def test_restart_and_no_authority(self):
        self.add(); self.m=self.reopen(); r=self.m.experiment_report()
        self.assertEqual(r['criteria_met'],1)
        self.assertFalse(r['measurements_independently_verified']); self.assertFalse(r['promotion_authorized'])
        self.assertEqual(self.m.inventory()['facts'],[])

    def test_duplicate_no_refresh(self):
        self.add(); before=self.m.path.read_bytes(); self.now+=1
        self.assertEqual(self.add()['state'],'already_recorded'); self.assertEqual(self.m.path.read_bytes(),before)

    def test_conflicting_replay(self):
        self.add(); self.b['c8']='pass'
        with self.assertRaises(ValueError): self.add()
        self.assertEqual(len(self.m.experiment_report()['records']),1)

    def test_repeat_warning_exact_scope(self):
        self.b['c0']='fail'; self.add()
        args=dict(suite='a'*64,baseline='b'*40,candidate='c'*40)
        self.assertTrue(self.m.experiment_report(**args)['repeat_warning'])
        self.assertFalse(self.m.experiment_report(**dict(args,candidate='d'*40))['repeat_warning'])
        self.assertFalse(self.m.experiment_report()['repeat_warning'])
        self.p['experiment_id']='second'; self.b['c0']='pass'; self.add()
        self.assertTrue(self.m.experiment_report(**args)['repeat_warning'])

    def test_incomplete_separate(self):
        self.b['c9']='skip'; self.add(); r=self.m.experiment_report()
        self.assertEqual(r['incomplete'],1); self.assertEqual(r['failed_comparisons'],0)

    def test_expiry_and_clear(self):
        self.add(); self.now+=TTL; self.m=self.reopen()
        self.assertEqual(self.m.experiment_report()['records'],[])
        self.add(); self.m.clear(); self.assertEqual(self.reopen().experiment_report()['records'],[])

    def test_failed_save(self):
        with patch.object(self.m,'_save',side_effect=OSError('disk')):
            with self.assertRaises(OSError): self.add()
        self.assertEqual(self.m.experiment_report()['records'],[])

    def test_invalid_stored_records(self):
        self.add(); r=self.m.experiment_report()['records'][0]
        for rows in ([dict(r,verified=True)],[dict(r,total=True)],[r,r],None):
            with self.assertRaises(ValueError): validate(rows)

    def test_report_detached_and_filtered(self):
        self.add(); r=self.m.experiment_report(); r['records'].clear()
        self.assertEqual(len(self.m.experiment_report()['records']),1)
        with self.assertRaises(ValueError): self.m.experiment_report(suite='bad')

    def test_capacity(self):
        for i in range(128):
            self.p['experiment_id']=f'run{i}'; self.add()
        self.p['experiment_id']='overflow'
        with self.assertRaises(ValueError): self.add()
        self.assertEqual(len(self.m.experiment_report()['records']),128)

if __name__=='__main__': unittest.main()
