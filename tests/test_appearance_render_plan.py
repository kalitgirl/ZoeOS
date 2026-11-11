import unittest
from zoeos_integration.character_appearance import BaseMorphology, CharacterAppearance, PermanentMark
from zoeos_integration.appearance_render_plan import AppearanceBinding, plan_appearance_layers


class AppearanceRenderPlanTests(unittest.TestCase):
    def setUp(self):
        self.appearance = CharacterAppearance(BaseMorphology(
            175, "violet", "pink", ("face",), ("body",)))

    def test_loaded_reviewed_layer_selected(self):
        self.appearance.set_style("hair_colour", "blue", authorised=True)
        binding = AppearanceBinding("hair_colour", "blue", "HairBlue", True, True)
        result = plan_appearance_layers(
            self.appearance, model_id="zoe", identity_id="zoe",
            available_parts={"HairBlue"}, bindings={("hair_colour", "blue"): binding})
        self.assertEqual(result["visible_overlay_parts"], ["HairBlue"])
        self.assertFalse(result["render_executed"])

    def test_missing_artwork_is_reported_not_faked(self):
        self.appearance.add_permanent_mark(
            PermanentMark("t1", "tattoo", "arm", "star"), authorised=True)
        result = plan_appearance_layers(
            self.appearance, model_id="zoe", identity_id="zoe",
            available_parts=set(), bindings={})
        self.assertEqual(result["pending_artwork"][0]["key"], "mark:t1")
        self.assertEqual(result["visible_overlay_parts"], [])


if __name__ == "__main__":
    unittest.main()
