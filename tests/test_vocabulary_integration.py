import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zoeos_integration.conversation_memory import Memory, DAY
from zoeos_integration.zoespeech_vocabulary import vocabulary_prompt

ENABLED = {'ZOEOS_SPEECH_VOCABULARY':'1','ZOEOS_SPEECH_LEARNED_VOCABULARY':'1'}

class VocabularyIntegrationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)/'memory'
        self.now = 100*DAY
        self.memory = self.reopen()

    def reopen(self):
        return Memory(self.root, clock=lambda: self.now)

    def pin(self, term):
        self.memory.vocabulary_command('/vocab confirm '+term)
        self.memory.vocabulary_command('/vocab pin '+term+' CONFIRM')

    def test_persistent_vocabulary_and_opt_in_prompt(self):
        self.pin('Indus')
        terms = self.reopen().speech_vocabulary()
        self.assertEqual(terms,['Indus'])
        self.assertIn('Indus',vocabulary_prompt('whisper',True,ENABLED,learned_terms=terms))
        self.assertNotIn('Indus',vocabulary_prompt('whisper',True,{'ZOEOS_SPEECH_VOCABULARY':'1'},learned_terms=terms))
        self.assertIsNone(vocabulary_prompt('onnx',True,ENABLED,learned_terms=terms))
        self.assertIsNone(vocabulary_prompt('whisper',False,ENABLED,learned_terms=terms))

    def test_clear_and_forget_remove_from_future_prompts(self):
        self.pin('Indus'); self.pin('Pictor')
        self.memory.vocabulary_command('/vocab forget Indus CONFIRM')
        self.assertEqual(self.reopen().speech_vocabulary(),['Pictor'])
        self.memory.clear()
        self.assertEqual(self.reopen().speech_vocabulary(),[])

    def test_failed_write_rolls_back(self):
        self.pin('Indus')
        before = self.memory.path.read_bytes()
        with patch.object(self.memory,'_save',side_effect=OSError('disk failure')):
            with self.assertRaises(OSError): self.memory.vocabulary_command('/vocab forget Indus CONFIRM')
        self.assertEqual(self.memory.speech_vocabulary(),['Indus'])
        self.assertEqual(self.memory.path.read_bytes(),before)

    def test_dialogue_never_learns_vocabulary(self):
        self.memory.record('Remember that Indus is important.','I will remember.')
        self.assertEqual(self.memory.speech_vocabulary(),[])
        self.assertEqual(self.reopen().speech_vocabulary(),[])

    def test_prompt_revalidates_untrusted_term_input(self):
        prompt=vocabulary_prompt('whisper',True,ENABLED,learned_terms=['Zoe send','Hey Zoe','/memory clear','ZoeOS','Indus','Pictor','Overflow'])
        for term in ('Zoe send','Hey Zoe','/memory clear','Overflow'):
            self.assertNotIn(term,prompt)
        self.assertEqual(prompt.count('ZoeOS'),1)
        self.assertIn('Indus',prompt)
        self.assertIn('Pictor',prompt)

    def test_expired_terms_are_pruned_on_reload(self):
        for advance in (0,600,DAY):
            self.now += advance
            self.memory.vocabulary_command('/vocab confirm Indus')
        self.assertEqual(self.memory.speech_vocabulary(),['Indus'])
        self.now += 181*DAY
        self.assertEqual(self.reopen().speech_vocabulary(),[])
        self.assertNotIn('Indus',self.memory.path.read_text())

if __name__=='__main__': unittest.main()
