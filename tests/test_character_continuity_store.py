"""Private Chronicles storage persistence/rollback tests (macOS and Linux)."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

from zoeos_integration.character_continuity import ContinuityError
from zoeos_integration.character_continuity_store import CharacterContinuityStore


class CharacterContinuityStoreTests(unittest.TestCase):
    def setUp(self):
        self.sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(self.sandbox.cleanup)
        self.store = CharacterContinuityStore(self.sandbox.name)

    def test_new_and_persisted_journal_survives_restart(self):
        self.assertEqual(self.store.read().chronicles, [])
        saved = self.store.append("appearance.set",
                                  {"field": "hair_colour", "value": "lavender"})
        self.assertEqual(saved["sequence"], 1)
        second = CharacterContinuityStore(self.sandbox.name)
        zoe = second.read()
        self.assertEqual(zoe.state["appearance"]["hair_colour"], "lavender")
        self.assertEqual(len(zoe.chronicles), 1)
        self.assertEqual(second.path.stat().st_mode & 0o777, 0o600)

    def test_failed_event_cannot_overwrite_valid_chronicles(self):
        self.store.append("appearance.set", {"field": "nails", "value": "plum"})
        original_bytes = self.store.path.read_bytes()
        with self.assertRaises(ContinuityError):
            self.store.append("appearance.set", {
                "field": "natural_eye_colour", "value": "different",
            })
        self.assertEqual(self.store.path.read_bytes(), original_bytes)

    def test_tampering_blocks_append_instead_of_resetting_history(self):
        self.store.append("appearance.set", {"field": "nails", "value": "plum"})
        doc = json.loads(self.store.path.read_text())
        doc["state"]["dna"]["natural_eye_colour"] = "green"
        self.store.path.write_text(json.dumps(doc))
        old = self.store.path.read_bytes()
        with self.assertRaises(ContinuityError):
            self.store.append("appearance.set", {"field": "nails", "value": "pink"})
        self.assertEqual(self.store.path.read_bytes(), old)

    def test_symlink_journal_is_rejected(self):
        target = Path(self.sandbox.name) / "elsewhere.json"
        target.write_text("{}")
        self.store._prepare_directory()
        self.store.path.symlink_to(target)
        with self.assertRaises(OSError):
            self.store.read()

    def test_reject_duplicate_json_keys(self):
        self.store._prepare_directory()
        self.store.path.write_text('{"schema":"wrong","schema":"duplicated"}')
        with self.assertRaises(ContinuityError):
            self.store.read()


if __name__ == "__main__":
    unittest.main()
