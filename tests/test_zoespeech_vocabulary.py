import unittest
from unittest.mock import patch
from zoeos_integration.zoespeech_vocabulary import (
    DEFAULT_TERMS, available, vocabulary_prompt, decoder_options,
)

ENABLED = {"ZOEOS_SPEECH_VOCABULARY": "1"}
BASE = {"language": "en", "task": "transcribe", "fp16": False,
        "condition_on_previous_text": False}


class VocabularyTests(unittest.TestCase):
    def test_default_off_even_when_requested(self):
        self.assertIsNone(vocabulary_prompt("whisper", True, {}))
        self.assertEqual(decoder_options("whisper", True, {}), BASE)

    def test_explicit_capture_opt_in_required(self):
        for requested in (False, None, 1, "true"):
            self.assertIsNone(vocabulary_prompt("whisper", requested, ENABLED))

    def test_default_project_names_and_british_english(self):
        prompt = vocabulary_prompt("whisper", True, ENABLED)
        self.assertTrue(prompt.startswith("British English. "))
        for term in DEFAULT_TERMS:
            self.assertIn(term, prompt)

    def test_onnx_and_unknown_backends_remain_unbiased(self):
        for backend in ("onnx", "unknown", None):
            self.assertFalse(available(backend, ENABLED))
            self.assertEqual(decoder_options(backend, True, ENABLED), BASE)

    def test_custom_terms_deduplicated_and_validated(self):
        env = {**ENABLED, "ZOEOS_SPEECH_TERMS": "zoeos, Indus, indus, Pictor, foo\nbar, bad:term, one two three four five"}
        prompt = vocabulary_prompt("whisper", True, env)
        self.assertEqual(prompt.lower().count("zoeos"), 1)
        self.assertEqual(prompt.lower().count("indus"), 1)
        self.assertIn("Pictor", prompt)
        for term in ("foo", "bad:term", "one two three"):
            self.assertNotIn(term, prompt)

    def test_custom_term_and_input_bounds(self):
        env = {**ENABLED, "ZOEOS_SPEECH_TERMS": ",".join(f"Custom{i:02d}" for i in range(20))}
        prompt = vocabulary_prompt("whisper", True, env)
        self.assertIn("Custom11", prompt)
        self.assertNotIn("Custom12", prompt)
        for raw in ("X" * 41, "Y" * 1025):
            self.assertEqual(vocabulary_prompt("whisper", True, {**ENABLED,"ZOEOS_SPEECH_TERMS":raw}),
                             vocabulary_prompt("whisper", True, ENABLED))

    def test_only_explicit_host_glossary_used(self):
        env = {**ENABLED, "CONVERSATION_HISTORY": "private conversation", "OPENAI_API_KEY": "secret token"}
        self.assertEqual(vocabulary_prompt("whisper", True, env), vocabulary_prompt("whisper", True, ENABLED))

    def test_decoder_preserves_baseline_options(self):
        options = decoder_options("whisper", True, ENABLED)
        self.assertEqual({k:v for k,v in options.items() if k!="initial_prompt"}, BASE)
        self.assertEqual(options["initial_prompt"], vocabulary_prompt("whisper", True, ENABLED))
        self.assertEqual(decoder_options("whisper", False, ENABLED), BASE)

    def test_environment_activation_requires_one(self):
        for value in ("yes", "true", "0", ""):
            self.assertFalse(available("whisper", {"ZOEOS_SPEECH_VOCABULARY":value}))
        with patch.dict("os.environ", ENABLED, clear=True):
            self.assertTrue(available("whisper"))
            self.assertIsNotNone(vocabulary_prompt("whisper", True))


if __name__ == "__main__":
    unittest.main()
