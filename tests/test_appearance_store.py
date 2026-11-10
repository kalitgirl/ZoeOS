import tempfile
import unittest
from pathlib import Path
from zoeos_integration.character_appearance import BaseMorphology, CharacterAppearance, PermanentMark
from zoeos_integration.appearance_store import save_appearance, load_appearance, chronicles_appearance_events


class AppearanceStoreTests(unittest.TestCase):
    def setUp(self):
        self.base = BaseMorphology(175, "violet", "pink", ("face-a",), ("body-a",))

    def test_round_trip_and_chronicles(self):
        appearance = CharacterAppearance(self.base)
        appearance.set_style("hair_colour", "blue", authorised=True)
        appearance.add_permanent_mark(PermanentMark("t1", "tattoo", "arm", "star"), authorised=True)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "appearance.json"
            save_appearance(path, appearance)
            loaded = load_appearance(path, approved_base=self.base)
            self.assertEqual(loaded.styling["hair_colour"], "blue")
            self.assertEqual(len(chronicles_appearance_events(loaded)), 2)

    def test_rejects_morphology_replacement(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "appearance.json"
            save_appearance(path, CharacterAppearance(self.base))
            different = BaseMorphology(180, "violet", "pink", ("face-a",), ("body-a",))
            with self.assertRaises(ValueError):
                load_appearance(path, approved_base=different)


if __name__ == "__main__":
    unittest.main()
