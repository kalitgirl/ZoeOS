import unittest
from zoeos_integration.rig_import_gate import RigInventory, REQUIRED_PARTS, assess_rig_import


class RigImportGateTests(unittest.TestCase):
    def test_unverified_package_cannot_be_staged(self):
        inventory = RigInventory("5.10.00", "zoe", "zoe", tuple(sorted(REQUIRED_PARTS)), ("walk",))
        result = assess_rig_import(inventory, expected_identity_id="zoe")
        self.assertFalse(result["eligible_for_staged_import"])
        self.assertFalse(result["merge_performed"])

    def test_verified_matching_inventory_can_be_staged(self):
        inventory = RigInventory("5.10.00", "zoe", "zoe", tuple(sorted(REQUIRED_PARTS)), ("walk",), True)
        result = assess_rig_import(inventory, expected_identity_id="zoe")
        self.assertTrue(result["eligible_for_staged_import"])
        self.assertFalse(result["active_avatar_replaced"])

    def test_identity_mismatch_blocks_staging(self):
        inventory = RigInventory("5.10.00", "zoe", "other", tuple(sorted(REQUIRED_PARTS)), (), True)
        self.assertFalse(assess_rig_import(inventory, expected_identity_id="zoe")["eligible_for_staged_import"])


if __name__ == "__main__":
    unittest.main()
