"""Trusted-host opt-in character continuity in the existing visual runtime."""
import tempfile
import unittest
from pathlib import Path

from zoeos_ui.runtime import ZoeVisualRuntime
from zoeos_integration.character_continuity_store import CharacterContinuityStore
from zoeos_integration.character_continuity import ContinuityError


class RuntimeCharacterContinuityTests(unittest.TestCase):
    def test_loads_existing_chronicles_without_exposing_private_history(self):
        with tempfile.TemporaryDirectory() as root:
            store = CharacterContinuityStore(root)
            store.append("personality.experience", {
                "evidence_id": "verified-owner-event-1",
                "trait": "playfulness", "signal": 1,
            })
            runtime = ZoeVisualRuntime()
            original_avatar = runtime.avatar
            hints = runtime.load_character_continuity(root)
            self.assertIs(runtime.avatar, original_avatar)
            self.assertEqual(hints["identity_id"], "zoe-canonical-adult-v1")
            self.assertEqual(hints, runtime.snapshot()["avatar"]["metadata"]["character_continuity"])
            self.assertNotIn("experienced_evidence_ids", str(hints))
            self.assertNotIn("verified-owner-event-1", str(runtime.snapshot()))
            runtime.event("wave")
            self.assertEqual(runtime.snapshot()["avatar"]["gesture"], "wave")
            self.assertIn("character_continuity", runtime.snapshot()["avatar"]["metadata"])

    def test_invalid_chronicles_leave_avatar_unchanged(self):
        with tempfile.TemporaryDirectory() as root:
            runtime = ZoeVisualRuntime()
            store = CharacterContinuityStore(root)
            store.append("appearance.set", {"field": "hairstyle", "value": "wavy"})
            Path(store.path).write_text('{"corrupt":true}', encoding="utf-8")
            with self.assertRaises(ContinuityError):
                runtime.load_character_continuity(root)
            self.assertEqual(runtime.snapshot()["avatar"]["metadata"], {})


if __name__ == "__main__":
    unittest.main()
