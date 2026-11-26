import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zoeos_integration.conversation_memory import Memory
from zoeos_integration.personality_profile import profile


class PersonalityPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)/"memory"
        self.memory=Memory(self.root)

    def test_mode_survives_restart(self):
        self.memory.set_personality_mode("creative")
        restored=Memory(self.root)
        self.assertEqual(restored.personality_mode(),"creative")

    def test_clear_resets_mode(self):
        self.memory.set_personality_mode("calm")
        self.memory.clear()
        self.assertEqual(Memory(self.root).personality_mode(),"natural")

    def test_failed_save_restores_mode(self):
        self.memory.set_personality_mode("focused")
        with patch.object(self.memory,"_save",side_effect=OSError("disk failure")):
            with self.assertRaises(OSError):
                self.memory.set_personality_mode("creative")
        self.assertEqual(self.memory.personality_mode(),"focused")
        self.assertEqual(Memory(self.root).personality_mode(),"focused")

    def test_mode_and_explicit_preferences_across_restart(self):
        self.memory.set_personality_mode("creative")
        self.memory.set_style("length","concise",explicit=True)
        restored=Memory(self.root)
        values={axis:row["value"] for axis,row in restored.style().items()}
        self.assertEqual(profile(restored.personality_mode(),preferences=values)["style"],
                         {"tone":"warm","length":"concise"})

    def test_invalid_mode_does_not_change_storage(self):
        with self.assertRaises(ValueError):
            self.memory.set_personality_mode("unknown")
        self.assertEqual(self.memory.personality_mode(),"natural")
        self.assertFalse(self.memory.path.exists())


if __name__=="__main__":
    unittest.main()
