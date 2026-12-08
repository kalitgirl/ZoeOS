import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zoeos_integration.conversation_memory import Memory, DAY
from zoeos_integration.research_memory import TTL


class ResearchMemoryTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/'memory'; self.now=200*DAY
        self.m=self.reopen()

    def reopen(self):
        return Memory(self.root,clock=lambda:self.now)

    def add(self,claim='rig',stance='supports',url='https://example.org/paper',text='Supplied observation',at=None):
        return self.m.research_command(f'add {claim} {self.now if at is None else at} {stance} {url} {text}')

    def test_restart_preserves_provenance_not_facts(self):
        self.add(); self.m=self.reopen()
        r=self.m.research_report('rig')
        self.assertEqual(r['claims'][0]['sources'][0]['url'],'https://example.org/paper')
        self.assertFalse(r['factual_accuracy_verified'])
        self.assertEqual(self.m.inventory()['facts'],[])
        self.assertEqual(self.m.recall('rig')['facts'],[])

    def test_duplicate_does_not_add_or_refresh(self):
        self.add(); before=self.m.path.read_bytes(); self.add()
        self.assertEqual(self.m.path.read_bytes(),before)
        self.assertEqual(len(self.m.research_report()['claims'][0]['sources']),1)

    def test_newer_observation_preserves_conflict(self):
        self.add(); self.now+=600; self.add(stance='contradicts')
        r=self.m.research_report()['claims'][0]
        self.assertEqual(r['state'],'conflicting_supplied_evidence')
        self.assertEqual([s['newer_same_url_observation'] for s in r['sources']],[True,False])

    def test_expiry_from_observation_not_storage(self):
        self.add(at=self.now-TTL+1); self.now+=1
        self.assertEqual(self.reopen().research_report()['claims'],[])

    def test_future_expired_and_query_urls_rejected(self):
        for kw in ({'at':self.now+1},{'at':self.now-TTL},{'url':'https://example.org/?private=123'},{'url':'https://example.org/a#section'},{'text':'API key abc'}):
            with self.assertRaises(ValueError): self.add(**kw)
        self.assertEqual(self.m.research_report()['claims'],[])

    def test_forget_and_clear(self):
        self.add(); self.add(claim='voice')
        with self.assertRaises(ValueError): self.m.research_command('forget rig')
        self.m.research_command('forget rig CONFIRM')
        self.assertEqual([r['claim_id'] for r in self.reopen().research_report()['claims']],['voice'])
        self.m.clear(); self.assertEqual(self.reopen().research_report()['claims'],[])

    def test_failed_write_rolls_back(self):
        self.add(); before=self.m.path.read_bytes()
        with patch.object(self.m,'_save',side_effect=OSError('disk')):
            with self.assertRaises(OSError): self.m.research_command('forget rig CONFIRM')
        self.assertEqual(len(self.m.research_report()['claims']),1)
        self.assertEqual(self.m.path.read_bytes(),before)

    def test_capacity(self):
        for i in range(64): self.add(claim=f'c{i}')
        with self.assertRaises(ValueError): self.add(claim='overflow')
        self.assertEqual(len(self.m.research_report()['claims']),64)

    def test_report_read_only_and_no_raw_excerpt(self):
        self.add(); before=self.m.path.read_bytes()
        r=self.m.research_report(); r['claims'].clear()
        text=self.m.research_command('review rig')
        self.assertIn('SHA-256',text); self.assertNotIn('Supplied observation',text)
        self.assertEqual(self.m.path.read_bytes(),before)
        self.assertEqual(len(self.m.research_report()['claims']),1)

    def test_show_returns_bounded_attributed_excerpts(self):
        for i in range(5):
            self.add(text=f'Observation {i}'); self.now+=1
        text=self.m.research_command('show rig')
        self.assertIn('Observation 4',text)
        self.assertNotIn('Observation 0',text)
        self.assertIn('not independently retrieved or verified',text)
        self.assertIn('Only the four latest',text)

    def test_invalid_stored_record_rejected(self):
        self.add(); self.m.state['research'][0]['verified']=True; self.m._save()
        with self.assertRaises(ValueError): self.reopen()

if __name__=='__main__': unittest.main()
