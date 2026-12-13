import json
import unittest
from dataclasses import replace

from Zoeanimation.checkpoint_selection import CheckpointSelection
from Zoeanimation.component_inventory import REQUIRED
from Zoeanimation.reviewed_component_loader import ComponentReview
from Zoeanimation.reviewed_job import encode_reviewed_job, decode_reviewed_job


class ReviewedJobTests(unittest.TestCase):
    def setUp(self):
        self.primary = CheckpointSelection("/cache", "Wan-AI/fixture", "a"*40, "/manifest", "b"*64)
        self.external = {"text_encoder": replace(self.primary, model_id="Other/encoder")}
        self.review = ComponentReview("c"*64, "fixture", "fixture", REQUIRED, True, True)

    def test_round_trip(self):
        encoded = encode_reviewed_job(self.primary, self.external, self.review)
        decoded = decode_reviewed_job(self.primary, json.loads(json.dumps(encoded)))
        self.assertEqual(decoded, (self.external, self.review))

    def test_legacy_path(self):
        self.assertIsNone(encode_reviewed_job(None, None, None))
        self.assertEqual(decode_reviewed_job(None, None), (None, None))

    def test_partial_review_rejected(self):
        for checkpoint, external, review in ((None, self.external, self.review),
                                             (self.primary, None, self.review),
                                             (self.primary, self.external, None)):
            with self.assertRaises(ValueError):
                encode_reviewed_job(checkpoint, external, review)

    def test_strict_review_flags(self):
        for review in (replace(self.review, private_uk_use_reviewed=1),
                       replace(self.review, compatibility_reviewed=False),
                       replace(self.review, approved_roles=frozenset())):
            with self.assertRaises(ValueError):
                encode_reviewed_job(self.primary, self.external, review)

    def test_unknown_role_and_duplicate_role(self):
        with self.assertRaises(ValueError):
            encode_reviewed_job(self.primary, {"unknown": self.primary}, self.review)
        data = encode_reviewed_job(self.primary, self.external, self.review)
        data["review"]["approved_roles"] = ["vae"] * len(REQUIRED)
        with self.assertRaises(ValueError):
            decode_reviewed_job(self.primary, data)

    def test_unknown_payload_field(self):
        data = encode_reviewed_job(self.primary, self.external, self.review)
        data["fallback"] = True
        with self.assertRaises(ValueError):
            decode_reviewed_job(self.primary, data)
