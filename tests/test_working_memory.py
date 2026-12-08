import unittest
from zoeos_integration.working_memory import WorkingMemory, validated_context, TTL
from zoeos_integration.conversation_memory import safe


class WorkingMemoryTests(unittest.TestCase):
    def setUp(self):
        self.now = 1000
        self.focus = WorkingMemory(clock=lambda:self.now)

    def cmd(self, text):
        return self.focus.command(text,safe)

    def test_switch_and_resume_distinct_checkpoints(self):
        self.cmd('start rig Validate rig'); self.cmd('note Check eyelash deformation')
        self.cmd('start voice Test voice'); self.cmd('note Measure playback delay')
        self.assertEqual(self.focus.context('Next')['checkpoint'],'Measure playback delay')
        self.cmd('resume rig')
        self.assertEqual(self.focus.context('continue')['checkpoint'],'Check eyelash deformation')

    def test_only_exact_continuations_get_context(self):
        self.cmd('start rig Validate rig')
        for text in ('next','Continue!','carry on','go on','resume?'):
            self.assertEqual(self.focus.context(text)['id'],'rig')
        for text in ('next week','continue voice generation','/skill animation','what about voice?',''):
            self.assertIsNone(self.focus.context(text))

    def test_pause_and_resume(self):
        self.cmd('start rig Validate rig'); self.cmd('pause')
        self.assertIsNone(self.focus.context('next'))
        self.cmd('resume rig'); self.assertIsNotNone(self.focus.context('next'))

    def test_expiry_not_extended_by_read(self):
        self.cmd('start rig Validate rig'); self.now += TTL-1
        self.cmd('list'); self.focus.context('next'); self.now+=1
        self.assertIsNone(self.focus.context('next')); self.assertFalse(self.focus.topics)

    def test_explicit_resume_refreshes_only_selected_topic(self):
        self.cmd('start rig Validate rig'); self.cmd('start voice Test voice')
        self.now+=TTL-1; self.cmd('resume rig'); self.now+=2
        self.assertEqual(self.focus.context('next')['id'],'rig')
        self.assertNotIn('voice',self.focus.topics)

    def test_bounds_and_no_overwrite(self):
        for i in range(8): self.cmd(f'start t{i} Topic {i}')
        for arg in ('start extra Extra','start t0 Changed','note '+'x'*241):
            with self.assertRaises(ValueError): self.cmd(arg)
        self.assertEqual(self.focus.topics['t0']['title'],'Topic 0')
        self.assertEqual(self.focus.selected,'t7')

    def test_reject_credential_and_control_text(self):
        for arg in ('start Bad Invalid ID','start rig password abc','start rig abc\x00def'):
            with self.assertRaises(ValueError): self.cmd(arg)
        self.cmd('start rig Validate rig')
        with self.assertRaises(ValueError): self.cmd('note API key 123')
        self.assertEqual(self.focus.context('next')['checkpoint'],'')

    def test_forget_and_clear_require_confirmation(self):
        self.cmd('start rig Validate rig')
        for arg in ('forget rig','clear'):
            with self.assertRaises(ValueError): self.cmd(arg)
        self.cmd('forget rig CONFIRM'); self.assertIsNone(self.focus.context('next'))
        self.cmd('start voice Test voice'); self.cmd('clear CONFIRM'); self.assertFalse(self.focus.topics)

    def test_session_only_and_detached_context(self):
        self.cmd('start rig Validate rig'); view=self.focus.context('next'); view['title']='changed'
        self.assertEqual(self.focus.context('next')['title'],'Validate rig')
        self.assertIsNone(WorkingMemory().context('next'))

    def test_context_boundary_revalidates(self):
        self.cmd('start rig Validate rig'); view=self.focus.context('next')
        self.assertEqual(validated_context(view,safe),view)
        for bad in (dict(view,permission=True),dict(view,title='password abc'),dict(view,id=[]),dict(view,checkpoint='x'*241),None):
            self.assertIsNone(validated_context(bad,safe))


if __name__=='__main__': unittest.main()
