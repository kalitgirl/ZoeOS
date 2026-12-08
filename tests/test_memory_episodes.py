import tempfile
import unittest
from pathlib import Path
from zoeos_integration.conversation_memory import Memory, DAY
from zoeos_integration.memory_timeline import timeline, episode_report, timeline_command


class EpisodeTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.now=100*DAY
        self.memory=Memory(Path(tmp.name)/'memory',clock=lambda:self.now)

    def note(self,text):
        self.memory.record('Remember that '+text,'Noted.')

    def test_current_turn_at_clock_is_included(self):
        self.note('ZoeOS rig needs testing')
        r=episode_report(self.memory,'ZoeOS')
        self.assertEqual(len(r['turns']),1)
        self.assertEqual(r['notes'][0]['at'],self.now)
        self.assertEqual(r['notes'][0]['source'],'owner_note_last_observed')
        self.assertTrue(r['retained_only'])

    def test_dialogue_expiry_does_not_recreate_episodes(self):
        self.note('ZoeOS rig needs testing'); self.now+=2*DAY
        r=episode_report(self.memory,'ZoeOS',days=7)
        self.assertEqual(r['turns'],[])
        self.assertEqual(len(r['notes']),1)
        self.assertEqual(r['preference_changes'],[])

    def test_explicit_preference_change(self):
        self.note('my favourite colour is purple'); self.now+=600
        self.memory.record('Actually, my favourite colour is blue','Noted.')
        r=episode_report(self.memory,'colour')
        self.assertEqual(len(r['preference_changes']),1)
        c=r['preference_changes'][0]
        self.assertEqual((c['previous'],c['current']),('purple','blue'))
        self.assertFalse(c['verified'])
        self.assertEqual(len(r['notes']),1)

    def test_assistant_claim_does_not_create_change(self):
        self.memory.record('Hello','Your favourite colour is purple.'); self.now+=600
        self.note('my favourite colour is blue')
        self.assertEqual(episode_report(self.memory,'colour')['preference_changes'],[])

    def test_equal_time_not_ordered_as_change(self):
        self.note('my favourite colour is purple'); self.note('my favourite colour is blue')
        self.assertEqual(episode_report(self.memory,'colour')['preference_changes'],[])

    def test_repeated_current_value_is_not_a_new_change(self):
        self.note('my favourite colour is purple'); self.now+=600
        self.note('my favourite colour is blue'); self.now+=600
        self.note('my favourite colour is blue')
        self.assertEqual(episode_report(self.memory,'colour')['preference_changes'],[])

    def test_time_and_topic_filter_and_legacy_timeline(self):
        self.note('Indus maintenance'); self.now+=600; self.note('Pictor inspection')
        self.assertEqual(len(episode_report(self.memory,'Indus')['notes']),1)
        self.assertEqual(len(timeline(self.memory,since=self.now-600,until=self.now)),1)
        self.assertEqual(len(episode_report(self.memory,'the')['notes']),0)
        self.now+=2*DAY
        self.assertEqual(episode_report(self.memory,'Indus',days=1)['notes'],[])

    def test_forgetting_and_clear(self):
        self.note('Indus maintenance'); fact=self.memory.inventory()['facts'][0]
        self.memory.forget(fact['id'])
        self.assertEqual(episode_report(self.memory,'Indus')['notes'],[])
        self.assertEqual(episode_report(self.memory,'Indus')['turns'],[])
        self.note('Pictor inspection'); self.memory.clear()
        self.assertEqual(episode_report(self.memory)['notes'],[])

    def test_bounds_and_read_only_report(self):
        for i in range(3): self.note(f'Note {i}'); self.now+=1
        before=self.memory.inventory(); r=episode_report(self.memory,limit=1)
        self.assertTrue(r['truncated']); self.assertEqual(len(r['turns']),1)
        self.assertEqual(self.memory.inventory(),before)
        for days in (0,181,True):
            with self.assertRaises(ValueError): episode_report(self.memory,days=days)
        for arg in ('yesterday','999','0','１２'):
            with self.assertRaises(ValueError): timeline_command(self.memory,arg)

    def test_command_labels_observation_not_event_date(self):
        self.note('ZoeOS release happened yesterday')
        text=timeline_command(self.memory,'7 ZoeOS')
        self.assertIn('UTC observation times only',text)
        self.assertIn('Not a complete history',text)
        self.assertIn('Last observed',text)
        self.assertIn('ZoeOS release happened yesterday',text)

if __name__=='__main__': unittest.main()
