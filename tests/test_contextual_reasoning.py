import tempfile
import unittest
from pathlib import Path
from zoeos_integration.conversation_memory import Memory
from zoeos_integration.contextual_reasoning import select, validated


class ContextTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.m=Memory(Path(tmp.name)/'memory')
        self.m.goal_command('/goal add rig 4 - Validate avatar rig')
        self.m.goal_command('/goal add animation 5 rig Test animation')
        self.m.goal_command('/goal add voice 3 - Test voice')

    def packet(self, query, **kwargs):
        return select(self.m.state.get('goals',{}),query,**kwargs)

    def test_relevant_goal_and_dependency(self):
        r=self.packet('What is next for animation?')['objectives']
        self.assertEqual(len(r),1); self.assertEqual(r[0]['state'],'waiting')
        self.assertEqual(r[0]['waiting_for'],['rig'])

    def test_owner_completion_changes_readiness_not_authority(self):
        self.m.goal_command('/goal done rig CONFIRM')
        r=self.packet('rig animation')['objectives']
        self.assertEqual([x['state'] for x in r],['ready_for_review','owner_completed'])
        self.assertNotIn('execution_authorized',r[0])

    def test_no_match_or_command(self):
        for q in ('hello','rigging','/skill animation','next'):
            self.assertIsNone(self.packet(q))

    def test_focus_only_for_continuation(self):
        focus={'id':'voice','title':'Test voice','checkpoint':'Measure latency'}
        self.assertEqual(self.packet('Next',focus=focus)['objectives'][0]['id'],'voice')
        self.assertEqual(self.packet('animation',focus=focus)['objectives'][0]['id'],'animation')

    def test_full_title_matching(self):
        self.m.goal_command('/goal add check 3 - Verify playback latency')
        self.assertEqual(self.packet('Please verify playback latency')['objectives'][0]['id'],'check')
        self.assertIsNone(self.packet('playback'))

    def test_diagnostics_are_topic_bounded(self):
        experience=[{'kind':'recent_recurring_issue','key':'animation/offline','count':3},
                    {'kind':'recent_reported_success','key':'voice','count':4},
                    {'kind':'recent_reported_success','key':'animation','count':True},None]
        self.assertEqual(self.packet('animation',experience=experience)['diagnostics'],[experience[0]])

    def test_read_only_and_detached(self):
        before=self.m.path.read_bytes(); p=self.packet('animation')
        p['objectives'][0]['waiting_for'].clear()
        self.assertEqual(self.packet('animation')['objectives'][0]['waiting_for'],['rig'])
        self.assertEqual(before,self.m.path.read_bytes())

    def test_validation_rejects_extra_authority(self):
        p=self.packet('animation'); self.assertEqual(validated(p),p)
        self.assertIsNone(validated(dict(p,execute=True)))
        p['objectives'][0]['state']=[]; self.assertIsNone(validated(p))

    def test_clear_removes_context(self):
        self.m.clear(); self.assertIsNone(self.packet('animation'))

    def test_bound_and_priority(self):
        for i in range(6): self.m.goal_command(f'/goal add g{i} {i%5+1} - Shared project')
        p=self.packet('Shared project')
        self.assertEqual(len(p['objectives']),4)
        self.assertEqual([r['priority'] for r in p['objectives']],[5,4,3,2])

if __name__=='__main__': unittest.main()
