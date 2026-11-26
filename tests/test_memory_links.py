import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zoeos_integration.conversation_memory import Memory, DAY
from zoeos_integration.memory_links import validate, expand

class MemoryLinkTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)/'memory'; self.now=100*DAY
        self.memory=self.reopen()
    def reopen(self):
        return Memory(self.root,clock=lambda:self.now)
    def note(self,text):
        self.memory.record('Remember that '+text,'Noted.')
        return self.memory.inventory()['facts'][-1]
    def link(self,a,b):
        return self.memory.link_command('link',a['id']+' '+b['id']+' CONFIRM')
    def recall(self,query):
        return self.memory.expand_recall(self.memory.recall(query)['facts'])
    def test_link_survives_restart_and_preserves_direct_result(self):
        a=self.note('Indus needs inspection'); b=self.note('Pictor requires maintenance')
        self.link(a,b); self.memory=self.reopen()
        results=self.recall('Indus')
        self.assertEqual([r['id'] for r in results],[a['id'],b['id']])
        self.assertEqual(results[1]['retrieval'],'owner_linked_note')
        self.assertNotIn('retrieval',self.memory.inventory()['facts'][1])
    def test_only_one_hop_and_no_reinforcement(self):
        a=self.note('Indus'); b=self.note('Pictor'); c=self.note('Stock')
        self.link(a,b); self.link(b,c)
        before=self.memory.inventory()
        for _ in range(3): self.assertEqual([r['id'] for r in self.recall('Indus')],[a['id'],b['id']])
        self.assertEqual(self.memory.inventory(),before)
    def test_forget_removes_edges_immediately_and_on_reload(self):
        a=self.note('Indus'); b=self.note('Pictor'); self.link(a,b)
        self.memory.forget(b['id'])
        self.assertEqual(self.memory.state['links'],[])
        self.assertEqual(self.reopen().state['links'],[])
    def test_expiry_removes_edges(self):
        a=self.note('Indus'); b=self.note('Pictor'); self.link(a,b); self.memory.pin(a['id'])
        self.now+=181*DAY; self.memory=self.reopen()
        self.assertEqual(self.memory.state['links'],[])
        self.assertEqual(len(self.recall('Indus')),1)
    def test_preference_supersession_removes_edges(self):
        a=self.note('my favourite colour is purple'); b=self.note('Design palette'); self.link(a,b)
        self.memory.record('Actually, my favourite colour is blue','Noted.')
        self.assertEqual(self.memory.state['links'],[])
    def test_explicit_confirmation_and_active_ids(self):
        a=self.note('Indus'); b=self.note('Pictor')
        for arg in (a['id']+' '+b['id'], a['id']+' '+a['id']+' CONFIRM', a['id']+' '+'0'*32+' CONFIRM'):
            with self.assertRaises(ValueError): self.memory.link_command('link',arg)
        self.assertEqual(self.memory.state['links'],[])
    def test_unlink_and_clear(self):
        a=self.note('Indus'); b=self.note('Pictor'); self.link(a,b); self.link(b,a)
        self.assertEqual(len(self.memory.state['links']),1)
        self.memory.link_command('unlink',a['id']+' '+b['id']+' CONFIRM')
        self.assertEqual(len(self.recall('Indus')),1)
        self.link(a,b); self.memory.clear(); self.assertEqual(self.reopen().state['links'],[])
    def test_failed_write_rolls_back(self):
        a=self.note('Indus'); b=self.note('Pictor'); before=self.memory.path.read_bytes()
        with patch.object(self.memory,'_save',side_effect=OSError('disk')):
            with self.assertRaises(OSError): self.link(a,b)
        self.assertEqual(self.memory.state['links'],[])
        self.assertEqual(self.memory.path.read_bytes(),before)
    def test_limit_and_stale_seeds(self):
        a=self.note('Indus'); b=self.note('Pictor'); c=self.note('Stock'); d=self.note('Delivery')
        for x in (b,c,d): self.link(a,x)
        self.assertEqual(len(self.recall('Indus')),3)
        self.assertEqual(self.memory.expand_recall([a],limit=1),[a])
        self.memory.forget(a['id']); self.assertEqual(self.memory.expand_recall([a]),[])
    def test_invalid_graph_rejected(self):
        a='a'*32; b='b'*32
        for links in ([[b,a]],[[a,a]],[[a,b],[a,b]],[[a,str(i).zfill(32)] for i in range(9)],None):
            with self.assertRaises(ValueError): validate(links)

if __name__=='__main__': unittest.main()
