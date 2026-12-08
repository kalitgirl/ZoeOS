import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from zoeos_integration.conversation_memory import Memory, DAY
from zoeos_integration.personality_profile import profile


class CognitiveMemoryIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'memory'
        self.now = 100 * DAY
        self.memory = self.reopen()

    def reopen(self):
        return Memory(self.root, clock=lambda: self.now)

    def seed(self):
        self.memory.record('Remember that I prefer tea.', 'I will remember your preference.')
        self.memory.set_style('length', 'concise', explicit=True)
        self.memory.set_personality_mode('creative')
        self.memory.goal_command('/goal add rig 5 - Validate the rig')
        self.memory.goal_command('/goal add animation 4 rig Validate animation')

    def test_shared_memory_restart_and_dependency_progress(self):
        self.seed()
        self.memory = self.reopen()
        self.assertEqual(self.memory.recent()[0]['assistant'], 'I will remember your preference.')
        self.assertEqual(self.memory.recall('tea')['facts'][0]['tier'], 'long')
        styles = {k: v['value'] for k, v in self.memory.style().items()}
        self.assertEqual(profile(self.memory.personality_mode(), preferences=styles)['style'],
                         {'tone': 'warm', 'length': 'concise'})
        self.assertEqual(self.memory.goal_command('/goal next')[1]['next'], ['rig'])
        self.memory.goal_command('/goal done rig CONFIRM')
        self.assertEqual(self.reopen().goal_command('/goal next')[1]['next'], ['animation'])

    def test_expiry_preserves_owner_objectives_and_mode(self):
        self.seed()
        self.now += 181 * DAY
        restored = self.reopen()
        self.assertEqual(restored.inventory(), {'turns': [], 'facts': []})
        self.assertEqual(restored.style(), {})
        self.assertEqual(restored.personality_mode(), 'creative')
        self.assertEqual(restored.goal_command('/goal next')[1]['next'], ['rig'])

    def test_clear_all_shared_state(self):
        self.seed()
        self.memory.clear()
        restored = self.reopen()
        self.assertEqual(restored.inventory(), {'turns': [], 'facts': []})
        self.assertEqual(restored.style(), {})
        self.assertEqual(restored.personality_mode(), 'natural')
        self.assertEqual(restored.goal_command('/goal list')[1]['total'], 0)

    def test_failed_clear_does_not_split_memory_and_disk(self):
        self.seed()
        before = self.memory.inventory()
        with patch.object(self.memory, '_save', side_effect=OSError('disk failure')):
            with self.assertRaises(OSError):
                self.memory.clear()
        self.assertEqual(self.memory.inventory(), before)
        self.assertEqual(self.memory.personality_mode(), 'creative')
        self.assertEqual(self.memory.goal_command('/goal list')[1]['total'], 2)
        self.assertEqual(self.reopen().inventory(), before)

    def test_failed_style_update_does_not_split_memory_and_disk(self):
        self.seed()
        before = self.memory.style()
        with patch.object(self.memory, '_save', side_effect=OSError('disk failure')):
            with self.assertRaises(OSError):
                self.memory.set_style('length', 'detailed', explicit=True)
        self.assertEqual(self.memory.style(), before)
        self.assertEqual(self.reopen().style(), before)

    def test_other_failed_mutations_do_not_resurface_later(self):
        self.seed()
        before = self.memory.inventory()
        styles = self.memory.style()
        fact_id = before['facts'][0]['id']
        mutations = (
            lambda: self.memory.record('I prefer coffee.', 'Noted.'),
            lambda: self.memory.pin(fact_id),
            lambda: self.memory.forget(fact_id),
            lambda: self.memory.reset_style(),
            lambda: self.memory.goal_command('/goal done rig CONFIRM'),
        )
        for mutation in mutations:
            with patch.object(self.memory, '_save', side_effect=OSError('disk failure')):
                with self.assertRaises(OSError):
                    mutation()
            self.assertEqual(self.memory.inventory(), before)
            self.assertEqual(self.memory.style(), styles)
            self.assertEqual(self.memory.goal_command('/goal next')[1]['next'], ['rig'])
        self.memory.set_personality_mode('calm')
        self.assertEqual(self.reopen().inventory(), before)
        self.assertEqual(self.reopen().style(), styles)

    def test_failed_expiry_can_be_retried(self):
        self.seed()
        before = self.memory.inventory()
        self.now += 181 * DAY
        with patch.object(self.memory, '_save', side_effect=OSError('disk failure')):
            with self.assertRaises(OSError):
                self.memory.inventory()
        self.assertEqual(self.memory.state['facts'], before['facts'])
        self.assertEqual(self.memory.inventory(), {'turns': [], 'facts': []})
        self.assertEqual(self.reopen().inventory(), {'turns': [], 'facts': []})

    def test_reported_milestone_does_not_complete_objective(self):
        self.seed()
        self.memory.record('I completed the rig.', 'Congratulations.')
        self.assertEqual(self.memory.goal_command('/goal next')[1]['next'], ['rig'])
        self.assertFalse(self.memory.recall('rig')['facts'][0]['salience']['verified'])


if __name__ == '__main__':
    unittest.main()
