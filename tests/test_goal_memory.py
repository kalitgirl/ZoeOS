import unittest
from copy import deepcopy
from zoeos_integration.goal_memory import command, report


class GoalTests(unittest.TestCase):
    def setUp(self):
        self.goals={}
        self.now=1000

    def run_command(self,text):
        self.now+=1
        self.goals,message,view=command(self.goals,text,self.now,lambda t: bool(t.strip()) and 'password' not in t)
        return message,view

    def test_dependencies_and_order(self):
        self.run_command('/goal add rig 3 - Finish rig')
        self.run_command('/goal add animation 5 rig Animate character')
        self.run_command('/goal add voice 4 - Test voice')
        self.assertEqual(report(self.goals)['next'],['voice','rig'])
        self.run_command('/goal done rig CONFIRM')
        self.assertEqual(report(self.goals)['next'],['animation','voice'])

    def test_blocked_completion(self):
        self.run_command('/goal add rig 1 - Finish rig')
        self.run_command('/goal add animation 5 rig Animate character')
        with self.assertRaises(ValueError): self.run_command('/goal done animation CONFIRM')
        self.assertEqual(self.goals['animation']['status'],'open')

    def test_cancellation_blocks_dependants(self):
        self.run_command('/goal add rig 1 - Finish rig')
        self.run_command('/goal add animation 5 rig Animate character')
        self.run_command('/goal cancel rig CONFIRM')
        self.assertEqual(report(self.goals)['next'],[])
        with self.assertRaises(ValueError): self.run_command('/goal remove rig CONFIRM')

    def test_owner_completion_not_verification(self):
        self.run_command('/goal add rig 1 - Finish rig')
        with self.assertRaises(ValueError): self.run_command('/goal done rig yes')
        message,view=self.run_command('/goal done rig CONFIRM')
        self.assertIn('not independently verified',message)
        self.assertEqual(view['completed'],1)
        self.assertFalse(view['execution_authorized'])

    def test_invalid_dependencies_and_duplicates(self):
        self.run_command('/goal add rig 1 - Finish rig')
        for text in ('/goal add rig 1 - Duplicate','/goal add a 2 missing Missing dependency','/goal add a 2 a Self dependency','/goal add a 2 rig,rig Duplicate dependency'):
            with self.assertRaises(ValueError): self.run_command(text)
        self.assertEqual(list(self.goals),['rig'])

    def test_corrupt_cycle_rejected(self):
        self.run_command('/goal add rig 1 - Finish rig')
        self.run_command('/goal add animation 5 rig Animate character')
        self.goals['rig']['dependencies']=['animation']
        with self.assertRaises(ValueError): report(self.goals)

    def test_priority_and_read_only_view(self):
        self.run_command('/goal add rig 1 - Finish rig')
        self.run_command('/goal add voice 4 - Test voice')
        self.run_command('/goal priority rig 5')
        before=deepcopy(self.goals)
        _,view=self.run_command('/goal next')
        self.assertEqual(view['next'],['rig','voice'])
        view['goals'][0]['title']='changed'
        self.assertEqual(self.goals,before)

    def test_title_filter_and_removal(self):
        with self.assertRaises(ValueError): self.run_command('/goal add secret 1 - save password')
        self.run_command('/goal add rig 1 - Finish rig')
        self.run_command('/goal remove rig CONFIRM')
        self.assertEqual(self.goals,{})

    def test_capacity_and_next_bound(self):
        for i in range(64): self.run_command(f'/goal add g{i} 3 - Milestone {i}')
        with self.assertRaises(ValueError): self.run_command('/goal add extra 3 - Extra')
        self.assertEqual(len(report(self.goals)['next']),5)


if __name__=='__main__':
    unittest.main()
