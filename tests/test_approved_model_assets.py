"""Verify the registered artwork bytes and the actual local GUI delivery path."""
from collections import Counter
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import hashlib
import io
import json
from pathlib import Path
import sys
from threading import Thread
import unittest

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
APPROVED = ROOT / "zoeos_ui/assets/approved"
REGISTRY = APPROVED / "registry.json"
REGISTRY_URL = "/assets/approved/registry.json"
CHARACTER_MANIFEST = ROOT / "character/ZoeOS_Character_Manifest_v1.0.json"
sys.path.insert(0, str(ROOT))

# Independent digests of the latest original JPEG uploads: registry edits must
# not conceal cropping, re-encoding or watermark removal.
STYLIZED_UPLOADS = (
    ("zoeos-reference-stylized-full-body-back", "7bda92b92ffcb55d84bf3be8f339e37a3451d746262d629899e1c219400d5a27", (880, 1168)),
    ("zoeos-reference-stylized-back-three-quarter-portrait", "97225b94ec4c5d36aad5b0d8bdf7fe29a02dd1babaaa520394d84e80851c305e", (880, 1168)),
    ("zoeos-reference-stylized-full-body-three-quarter-posed", "ccf2653c3851ac0072359e165e79caa970f42fe633be5de75cc4cdc40c3d679d", (880, 1168)),
    ("zoeos-reference-stylized-front-three-quarter-portrait", "249fb979794eb2d4a157e90f7d36d2ed724a5c20e6218cdf1319b4ae93d35c9d", (880, 1168)),
    ("zoeos-reference-stylized-face-front-closeup", "12d776a291be7634400831b6f139090c3936fd26194ea53398dc19716c70267c", (880, 1168)),
    ("zoeos-reference-stylized-back-three-quarter-portrait-alternate", "37f4342d7ed336e59eeeef85b02365c07cdca5204f8f1b828112720d84f539ef", (880, 1168)),
    ("zoeos-reference-stylized-full-body-front-posed", "205a73f43ecdabfcfe33287a707df45effe3a848f697d8aece8fee41295a52f7", (776, 1280)),
)

# Independently inspected originals, in upload order. Every digest and byte
# count comes from the attachment, not the editable registry. The remaining
# fields record observed feature states and authoring candidates, not an
# assertion that the JPEG patches are transparent, aligned or rigged.
FACIAL_UPLOADS = (
    ("zoeos-facial-mouth-open-tongue-extended-variant-a",
     "4bd9ca86768c35a8497208498d9b2bc174d510168e4dbef29630ebf5b54f02b6",
     (1280, 960), 34370, "mouth", "Mouth_Open_Tongue_Extended_Variant_A",
     ("ParamMouthOpenY", "ParamMouthForm"), "white"),
    ("zoeos-facial-mouth-open-tongue-extended-variant-b",
     "44b4a733127b9b3534b537668a738fbfe24e7b37e3d5e577a7b52c85efbbca16",
     (1280, 960), 60212, "mouth", "Mouth_Open_Tongue_Extended_Variant_B",
     ("ParamMouthOpenY", "ParamMouthForm"), "white"),
    ("zoeos-facial-mouth-closed-variant-a",
     "32eb2be75894a9905b843e9cd524d504f95719eb1c75320ce05fea164c349163",
     (1280, 960), 46882, "mouth", "Mouth_Closed_Variant_A",
     ("ParamMouthOpenY", "ParamMouthForm"), "white"),
    ("zoeos-facial-eyelid-closed-curved-variant-a",
     "18426ec59522ffd4229e92087e611e41681f297f7fb41cc87d1b6f93022695c5",
     (1280, 960), 58634, "eyelid", "Eyelid_Closed_Curved_Variant_A",
     ("ParamEyeLOpen", "ParamEyeROpen"), "white"),
    ("zoeos-facial-eyelid-closed-curved-variant-b",
     "870ea5bcfe5068d778c8240653086e9710f9505714cc7cc888382684b81ad4c3",
     (1280, 960), 60489, "eyelid", "Eyelid_Closed_Curved_Variant_B",
     ("ParamEyeLOpen", "ParamEyeROpen"), "white-with-edge-content"),
    ("zoeos-facial-eyelid-closed-flat-variant-a",
     "ade5a4a8c3dc5dfa8c8b6a6426b616a8f125b73d3ea667f36f21ba6e730f60aa",
     (1280, 960), 61896, "eyelid", "Eyelid_Closed_Flat_Variant_A",
     ("ParamEyeLOpen", "ParamEyeROpen"), "white-with-edge-content"),
    ("zoeos-facial-eyelid-closed-flat-variant-b",
     "ae2503330360122f663465a724e44f89b33de91ab2c8cd36224e11452f2c673c",
     (1280, 960), 50847, "eyelid", "Eyelid_Closed_Flat_Variant_B",
     ("ParamEyeLOpen", "ParamEyeROpen"), "white-with-edge-content"),
    ("zoeos-facial-mouth-parted-teeth",
     "733706f3d1c87c6b9013ee09acbd8a9665e37b0130fa2a7ac3e28b210430f643",
     (1280, 960), 41000, "mouth", "Mouth_Parted_Teeth",
     ("ParamMouthOpenY", "ParamMouthForm"), "white"),
    ("zoeos-facial-mouth-closed-variant-b",
     "8d3b2807769dbeb0c1da798dcd8b4c33586f978b490bea15f88f888996f4dc6c",
     (1280, 960), 41136, "mouth", "Mouth_Closed_Variant_B",
     ("ParamMouthOpenY", "ParamMouthForm"), "white"),
    ("zoeos-facial-iris-purple-highlighted",
     "2dc82e059343510cf2b18c4e0d1705b57f207ada4d98814baad85d36ff4380f6",
     (1280, 960), 48963, "iris", "Iris_Purple_Highlighted",
     ("ParamEyeBallX", "ParamEyeBallY"), "white"),
    ("zoeos-facial-iris-purple-highlighted-variant-b",
     "b71bad9e2375df7903d71710ff33d796fa0152e73955bdee573632cff35cc8ac",
     (1280, 960), 48417, "iris", "Iris_Purple_Highlighted_Variant_B",
     ("ParamEyeBallX", "ParamEyeBallY"), "white"),
    ("zoeos-facial-eyebrows-two-shapes-combined",
     "f3635cb449434b2d6c93000c4d3af92cbcd6fa4fb8fc074ec4910ade774e2a86",
     (1280, 960), 34655, "eyebrows", "Eyebrows_Two_Shapes_Combined",
     ("ParamBrowLY", "ParamBrowRY", "ParamBrowLAngle", "ParamBrowRAngle"), "white"),
    ("zoeos-facial-eye-open-with-brow-variant-a",
     "b999496f7826f512fcb110efecd4e7f76fc5aed939062fc464e194f5c6a64742",
     (1280, 960), 55751, "eye", "Eye_Open_With_Brow_Variant_A",
     ("ParamEyeLOpen", "ParamEyeROpen", "ParamEyeBallX", "ParamEyeBallY"), "white"),
    ("zoeos-facial-eye-open-with-brow-variant-b",
     "d43e656c75a7ce2e8a1e8ba9a76a03d1c435e473b5ee163389eb1e991ec99631",
     (1280, 960), 54759, "eye", "Eye_Open_With_Brow_Variant_B",
     ("ParamEyeLOpen", "ParamEyeROpen", "ParamEyeBallX", "ParamEyeBallY"),
     "white-with-edge-content"),
    ("zoeos-facial-face-front-combined",
     "d35be6c314baee861b67b9df325c168d74c1ed46d412d51744bd19abc7de2487",
     (1280, 960), 51939, "face", "Face_Front_Combined",
     ("ParamAngleX", "ParamAngleY", "ParamAngleZ"), "white"),
    ("zoeos-facial-mouth-open-tongue-visible",
     "e8ed5936ca6ca996bf97705d0e62a66677da65d94c4a536d674d847afb2a0181",
     (1280, 960), 46703, "mouth", "Mouth_Open_Tongue_Visible",
     ("ParamMouthOpenY", "ParamMouthForm"), "white"),
    ("zoeos-facial-mouth-closed-variant-c",
     "6705f8ceded27795c394c122489f0d28fac62446be793c6b5f0a0868977a1a35",
     (1280, 960), 42061, "mouth", "Mouth_Closed_Variant_C",
     ("ParamMouthOpenY", "ParamMouthForm"), "white"),
    ("zoeos-facial-mouth-smile-teeth-closed",
     "584aee43b94f21ab739376001a09ec2a8e96cc6a85de9d76a6b966fc10a5f059",
     (1280, 960), 71316, "mouth", "Mouth_Smile_Teeth_Closed",
     ("ParamMouthOpenY", "ParamMouthForm"), "white"),
    ("zoeos-facial-mouth-smile-open-teeth",
     "d6be385e639e8db8bdc508628df3c31e70c7b6c80829b6a665ba9fe947438ee1",
     (1280, 960), 71429, "mouth", "Mouth_Smile_Open_Teeth",
     ("ParamMouthOpenY", "ParamMouthForm"), "white"),
    ("zoeos-facial-mouth-open-tongue-extended-variant-c",
     "29aa49ded040e0abeadadbbc458b2be9c24d5e54485cbff76135021df92f3be9",
     (1280, 960), 50187, "mouth", "Mouth_Open_Tongue_Extended_Variant_C",
     ("ParamMouthOpenY", "ParamMouthForm"), "white"),
    ("zoeos-facial-mouth-closed-variant-d",
     "3d69b4c8f87e7908562eb600e4be27748c1b7249f1fd1763f3136e7eed405df8",
     (1280, 960), 37357, "mouth", "Mouth_Closed_Variant_D",
     ("ParamMouthOpenY", "ParamMouthForm"), "white"),
    ("zoeos-facial-mouth-closed-variant-e",
     "fba4589fb730855e2238db5e121cda8482a0f4093b25ef72561490902e85e9a9",
     (1280, 960), 38369, "mouth", "Mouth_Closed_Variant_E",
     ("ParamMouthOpenY", "ParamMouthForm"), "white"),
    ("zoeos-facial-mouth-closed-variant-f",
     "e76f87d47b50a2235e67722d33c7a5a436cc9e3597870fc8683f0ca8afdd7840",
     (1280, 960), 37649, "mouth", "Mouth_Closed_Variant_F",
     ("ParamMouthOpenY", "ParamMouthForm"), "white"),
    ("zoeos-facial-mouth-open-tongue-extended-with-edge-content",
     "2d3e591ba9566be4bfc8f8c6e3f0a74c1b5c4287a8675ebdbbb6434f582c2a60",
     (1280, 960), 55643, "mouth", "Mouth_Open_Tongue_Extended_With_Edge_Content",
     ("ParamMouthOpenY", "ParamMouthForm"), "white-with-edge-content"),
    ("zoeos-facial-mouth-parted-variant-b",
     "651d8d45ab6c28b06739dfbf881d0e35e35f419c24b0534dd0f255eaaf5e7744",
     (1280, 960), 37896, "mouth", "Mouth_Parted_Variant_B",
     ("ParamMouthOpenY", "ParamMouthForm"), "white-with-edge-content"),
    ("zoeos-facial-eye-open-skin-patch-variant-a",
     "999f62619f9f2ca9f3b626f7de59a368d1030615527e56a12fb35d04c7b40824",
     (1280, 960), 64806, "eye", "Eye_Open_Skin_Patch_Variant_A",
     ("ParamEyeLOpen", "ParamEyeROpen", "ParamEyeBallX", "ParamEyeBallY"), "white"),
    ("zoeos-facial-eye-open-skin-patch-variant-b",
     "ccdb8ca9c23e9a71068f768ad8d1cc8b653e0f6aeb376bd35d5c231d0cce3f83",
     (1280, 960), 65068, "eye", "Eye_Open_Skin_Patch_Variant_B",
     ("ParamEyeLOpen", "ParamEyeROpen", "ParamEyeBallX", "ParamEyeBallY"), "white"),
    ("zoeos-facial-eyelid-closed-skin-variant-a",
     "e1317349fda3cb5bc207cd3e828f3604bfd406134e5bf7f63c2aea4ce7ad3751",
     (1280, 960), 35511, "eyelid", "Eyelid_Closed_Skin_Variant_A",
     ("ParamEyeLOpen", "ParamEyeROpen"), "white-with-edge-content"),
    ("zoeos-facial-eyelid-closed-skin-variant-b",
     "87303679bc3c9eff37a979868d5872f10662a4ee5dbf2d35d7e34387b91fb77e",
     (1280, 960), 35017, "eyelid", "Eyelid_Closed_Skin_Variant_B",
     ("ParamEyeLOpen", "ParamEyeROpen"), "white"),
)
# Exact original repeats share one source asset but retain every submission.
# The two iris originals look similar; their different original bytes require
# separate entries. Only matching SHA256 originals share a registry entry.
FACIAL_BATCH_ASSETS = (
    (5, tuple(row[0] for row in FACIAL_UPLOADS[:10])),
    (6, tuple(row[0] for row in FACIAL_UPLOADS[10:20])),
    (7, (
        "zoeos-facial-mouth-closed-variant-d",
        "zoeos-facial-mouth-closed-variant-e",
        "zoeos-facial-mouth-closed-variant-f",
        "zoeos-facial-mouth-open-tongue-extended-with-edge-content",
        "zoeos-facial-mouth-parted-variant-b",
        "zoeos-facial-eye-open-skin-patch-variant-a",
        "zoeos-facial-eye-open-skin-patch-variant-b",
        "zoeos-facial-eyelid-closed-skin-variant-a",
        "zoeos-facial-eyelid-closed-skin-variant-b",
        "zoeos-facial-mouth-open-tongue-extended-variant-c",
    )),
    (8, (
        "zoeos-facial-eyelid-closed-skin-variant-a",
        "zoeos-facial-eyelid-closed-skin-variant-b",
        "zoeos-facial-mouth-open-tongue-extended-variant-c",
        "zoeos-facial-face-front-combined",
        "zoeos-facial-mouth-smile-teeth-closed",
        "zoeos-facial-mouth-smile-open-teeth",
        "zoeos-facial-mouth-open-tongue-visible",
        "zoeos-facial-mouth-closed-variant-c",
    )),
)
FACIAL_EDGE_CONTENT_IDS = frozenset({
    "zoeos-facial-eyelid-closed-curved-variant-b",
    "zoeos-facial-eyelid-closed-flat-variant-a",
    "zoeos-facial-eyelid-closed-flat-variant-b",
    "zoeos-facial-eye-open-with-brow-variant-b",
    "zoeos-facial-mouth-open-tongue-extended-with-edge-content",
    "zoeos-facial-mouth-parted-variant-b",
    "zoeos-facial-eyelid-closed-skin-variant-a",
})


class ApprovedModelAssetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
        cls.assets = cls.registry["assets"]

    def test_registry_has_unique_named_artwork_and_layers(self):
        self.assertEqual(self.registry["schema_version"], 1)
        self.assertTrue(self.registry["registry_id"])
        self.assertEqual(len(self.assets), 54)
        for field in ("id", "filename", "name", "sha256"):
            values = [asset[field] for asset in self.assets]
            self.assertEqual(len(set(values)), 54, field)
        layers = [asset["binding"]["layer_name"] for asset in self.assets]
        self.assertEqual(len(set(layers)), 54)
        self.assertEqual(Counter(asset["kind"] for asset in self.assets),
                         {"anatomy": 43, "character": 10, "reference": 1})

    def test_artwork_paths_cannot_escape_the_approved_directory(self):
        for asset in self.assets:
            with self.subTest(asset=asset["id"]):
                self.assertRegex(asset["id"], r"^zoeos-[a-z0-9-]+$")
                self.assertRegex(asset["filename"], r"^zoeos-[a-z0-9-]+\.jpg$")
                self.assertEqual(asset["url"], "/assets/approved/" + asset["filename"])
                self.assertEqual((APPROVED / asset["filename"]).resolve().parent,
                                 APPROVED.resolve())
        self.assertEqual({path.name for path in APPROVED.glob("*.jpg")},
                         {asset["filename"] for asset in self.assets})

    def test_actual_image_bytes_decode_and_match_the_registry(self):
        for asset in self.assets:
            with self.subTest(asset=asset["id"]):
                raw = (APPROVED / asset["filename"]).read_bytes()
                self.assertEqual(hashlib.sha256(raw).hexdigest(), asset["sha256"])
                with Image.open(io.BytesIO(raw)) as image:
                    image.verify()
                with Image.open(io.BytesIO(raw)) as image:
                    image.load()
                    self.assertEqual(image.format, "JPEG")
                    self.assertEqual(image.size, (asset["width"], asset["height"]))
                    self.assertEqual(Image.MIME[image.format], asset["mime_type"])
                    self.assertNotIn("A", image.getbands())
                    background = asset["opaque_background"]
                    self.assertIn(background, {"white", "black", "mixed", "peach-studio",
                                               "white-with-edge-content"})
                    if background == "peach-studio":
                        # This studio gradient is part of the uploaded image;
                        # independent original digests below protect its pixels.
                        self.assertEqual(asset["reference_set"], "zoeos-stylized-likeness-v1")
                        self.assertEqual(asset["kind"], "character")
                        continue
                    if background == "mixed":
                        # A composite reference page has content at its edges;
                        # only the character sheet may opt out of corner checks.
                        self.assertEqual(asset["kind"], "reference")
                        self.assertEqual(asset["region"], "character_sheet")
                        self.assertEqual(asset["id"], "zoeos-reference-live2d-character-sheet")
                        continue
                    rgb = image.convert("RGB")
                    if background == "white-with-edge-content":
                        # Seven verified facial crops reach a corner with skin
                        # paint or neighboring content. Independent hashes and
                        # observed regions keep this a narrow source exception.
                        self.assertIn(asset["id"], FACIAL_EDGE_CONTENT_IDS)
                        self.assertEqual(asset["asset_set"], "zoeos-facial-parts-v1")
                        self.assertEqual(asset["asset_family"], "facial_part")
                        original = next(row for row in FACIAL_UPLOADS
                                        if row[0] == asset["id"])
                        self.assertEqual(asset["region"], original[4])
                        self.assertEqual(hashlib.sha256(raw).hexdigest(), original[1])
                        self.assertEqual(original[7], background)
                        corners = ((0, 0), (image.width - 1, 0),
                                   (0, image.height - 1),
                                   (image.width - 1, image.height - 1))
                        self.assertTrue(any(min(rgb.getpixel(point)) < 245
                                            for point in corners))
                        continue
                    for point in ((0, 0), (image.width - 1, 0),
                                  (0, image.height - 1),
                                  (image.width - 1, image.height - 1)):
                        pixel = rgb.getpixel(point)
                        if background == "white":
                            self.assertGreaterEqual(min(pixel), 245)
                        else:
                            self.assertLessEqual(max(pixel), 10)

    def test_all_upload_batches_are_preserved_and_duplicate_is_shared(self):
        sources = {}
        for asset in self.assets:
            self.assertTrue(asset["source_attachments"])
            for source in asset["source_attachments"]:
                key = (source["batch"], source["order"])
                self.assertNotIn(key, sources)
                self.assertTrue(source["filename"])
                sources[key] = asset["id"]
        expected = {(1, order) for order in range(1, 11)}
        expected.update((2, order) for order in range(1, 9))
        expected.add((3, 1))
        expected.update((4, order) for order in range(1, 8))
        expected.update((5, order) for order in range(1, 11))
        expected.update((6, order) for order in range(1, 11))
        expected.update((7, order) for order in range(1, 11))
        expected.update((8, order) for order in range(1, 9))
        self.assertEqual(set(sources), expected)
        self.assertEqual(len(sources), 64)
        self.assertEqual(sources[(1, 10)], sources[(2, 6)])
        self.assertEqual(sorted(Counter(sources.values()).values()),
                         [1] * 45 + [2] * 8 + [3])
        for batch, identities in FACIAL_BATCH_ASSETS:
            for order, identity in enumerate(identities, 1):
                with self.subTest(batch=batch, order=order):
                    self.assertEqual(sources[(batch, order)], identity)

    def test_stylized_likeness_references_preserve_every_original_upload(self):
        actual = [asset for asset in self.assets
                  if asset.get("reference_set") == "zoeos-stylized-likeness-v1"]
        self.assertEqual([asset["id"] for asset in actual],
                         [identity for identity, _, _ in STYLIZED_UPLOADS])
        for order, (asset, (_, digest, dimensions)) in enumerate(zip(actual, STYLIZED_UPLOADS), 1):
            with self.subTest(asset=asset["id"]):
                raw = (APPROVED / asset["filename"]).read_bytes()
                self.assertEqual(hashlib.sha256(raw).hexdigest(), digest)
                self.assertEqual(asset["sha256"], digest)
                self.assertEqual((asset["width"], asset["height"]), dimensions)
                self.assertEqual(asset["source_attachments"],
                                 [{"batch": 4, "order": order, "filename": f"{order}-Photo-{order}.jpg"}])
                self.assertEqual(asset["watermark"], "KlingAI")
                self.assertEqual(asset["kind"], "character")
                self.assertIsNone(asset["laterality"])
                self.assertTrue(asset["binding"]["layer_name"].startswith("Reference_Stylized_"))

    def test_facial_parts_preserve_uploads_and_bind_only_observed_feature_states(self):
        actual = [asset for asset in self.assets
                  if asset.get("asset_set") == "zoeos-facial-parts-v1"]
        expected_ids = [row[0] for row in FACIAL_UPLOADS]
        self.assertEqual([asset["id"] for asset in actual], expected_ids)
        self.assertEqual(len({row[1] for row in FACIAL_UPLOADS}), 29)
        self.assertEqual(sum(row[3] for row in FACIAL_UPLOADS), 1438962)
        submissions = {row[0]: [] for row in FACIAL_UPLOADS}
        for batch, identities in FACIAL_BATCH_ASSETS:
            for order, identity in enumerate(identities, 1):
                submissions[identity].append({"batch": batch, "order": order,
                                              "filename": f"{order}-Photo-{order}.jpg"})
        self.assertEqual(sum(len(entries) for entries in submissions.values()), 38)
        for asset, original in zip(actual, FACIAL_UPLOADS):
            identity, digest, dimensions, byte_count, region, layer, parameters, background = original
            with self.subTest(asset=identity):
                raw = (APPROVED / asset["filename"]).read_bytes()
                self.assertEqual(asset["filename"], identity + ".jpg")
                self.assertEqual(len(raw), byte_count)
                self.assertEqual(hashlib.sha256(raw).hexdigest(), digest)
                self.assertEqual(asset["sha256"], digest)
                with Image.open(io.BytesIO(raw)) as image:
                    self.assertEqual(image.size, dimensions)
                    self.assertEqual(image.mode, "RGB")
                self.assertEqual((asset["width"], asset["height"]), dimensions)
                self.assertEqual(asset["source_attachments"], submissions[identity])
                self.assertEqual(asset["kind"], "anatomy")
                self.assertEqual(asset["asset_family"], "facial_part")
                self.assertEqual(asset["view"],
                                 "front_combined" if region == "face" else "isolated_feature")
                self.assertEqual(asset["region"], region)
                self.assertEqual(asset["opaque_background"], background)
                self.assertIsNone(asset["laterality"])
                if region in {"eye", "eyelid", "iris", "eyebrows"}:
                    self.assertEqual(asset["laterality_basis"],
                                     "No anatomical-side label or registered face orientation supplied.")
                    self.assertNotIn("Left", asset["binding"]["layer_name"])
                    self.assertNotIn("Right", asset["binding"]["layer_name"])
                else:
                    self.assertEqual(asset["laterality_basis"], "Single central facial feature.")
                binding = asset["binding"]
                self.assertEqual(binding["semantic_part"], region)
                self.assertEqual(binding["layer_name"], layer)
                self.assertEqual(tuple(binding["parameters"]), parameters)
                self.assertEqual(binding["parameter_usage"], "candidate_cubism_authoring_ids")
                self.assertEqual(binding["usage"], "authoring_reference")
                self.assertIs(binding["runtime_ready"], False)
                self.assertEqual(asset["authoring"]["status"], "supplied_source_part")
                for capability in ("transparent", "aligned", "keyforms_authored"):
                    self.assertIs(asset["authoring"][capability], False)
                self.assertTrue(asset["authoring"]["observations"])

    def test_combined_sources_retain_features_and_similar_irises_remain_distinct(self):
        facial = {asset["id"]: asset for asset in self.assets
                  if asset.get("asset_set") == "zoeos-facial-parts-v1"}
        irises = [asset for asset in facial.values() if asset["region"] == "iris"]
        self.assertEqual(len(irises), 2)
        self.assertEqual(len({asset["sha256"] for asset in irises}), 2)
        self.assertEqual([asset["source_attachments"] for asset in irises], [
            [{"batch": 5, "order": 10, "filename": "10-Photo-10.jpg"}],
            [{"batch": 6, "order": 1, "filename": "1-Photo-1.jpg"}],
        ])
        brows = [asset for asset in facial.values() if asset["region"] == "eyebrows"]
        self.assertEqual(len(brows), 1)
        self.assertEqual(brows[0]["id"], "zoeos-facial-eyebrows-two-shapes-combined")
        self.assertIn("two", brows[0]["authoring"]["observations"].lower())
        self.assertIn("combined", brows[0]["authoring"]["observations"].lower())
        self.assertIsNone(brows[0]["laterality"])
        face = facial["zoeos-facial-face-front-combined"]
        self.assertEqual(face["view"], "front_combined")
        # This bald face already has painted eyes/lips. It is not blank face
        # underpaint that could silently fill the old cutout's feature holes.
        observed = face["authoring"]["observations"].lower()
        for feature in ("ears", "open purple eyes", "brows", "nose", "closed lips", "combined"):
            self.assertIn(feature, observed)
        self.assertEqual(face["authoring"]["status"], "supplied_source_part")
        self.assertIs(face["binding"]["runtime_ready"], False)

    def test_facial_sources_do_not_activate_unpainted_existing_rig_controls(self):
        manifest = json.loads(CHARACTER_MANIFEST.read_text(encoding="utf-8"))
        authoring = manifest["live2d_authoring"]
        sources = authoring["facial_source_parts"]
        self.assertEqual(sources["asset_set"], "zoeos-facial-parts-v1")
        self.assertEqual(sources["asset_ids"], [row[0] for row in FACIAL_UPLOADS])
        self.assertEqual(sources["status"], "supplied_awaiting_alignment_and_keyforms")
        self.assertEqual(sources["source_part_count"], 29)
        self.assertEqual(sources["source_submission_count"], 38)
        self.assertEqual(sources["mouth_states"], 15)
        self.assertEqual(sources["eyelid_states"], 6)
        self.assertEqual(sources["iris_sources"], 2)
        self.assertEqual(sources["open_eye_sources"], 4)
        self.assertEqual(sources["eyebrow_sources"], 1)
        self.assertEqual(sources["combined_face_sources"], 1)
        self.assertEqual(Counter(row[4] for row in FACIAL_UPLOADS),
                         {"mouth": 15, "eyelid": 6, "iris": 2,
                          "eye": 4, "eyebrows": 1, "face": 1})
        self.assertIs(authoring["compiled_model_ready"], False)
        # Receiving real source paint must not automatically enable continuous
        # facial deformation on the earlier source-cutout authoring package.
        rig = json.loads((ROOT / authoring["file"]).read_text(encoding="utf-8"))
        controls = {parameter["id"]: parameter for parameter in rig["parameters"]}
        candidates = {parameter for row in FACIAL_UPLOADS[:10] for parameter in row[6]}
        self.assertEqual(candidates,
                         {"ParamMouthOpenY", "ParamMouthForm", "ParamEyeLOpen",
                          "ParamEyeROpen", "ParamEyeBallX", "ParamEyeBallY"})
        for identity in candidates:
            with self.subTest(parameter=identity):
                self.assertEqual(controls[identity]["preview_support"], "requires_paint")
                self.assertIsNone(controls[identity]["source"])
                self.assertTrue(all(not keyform["effects"]
                                    for keyform in controls[identity]["keyforms"]))

    def test_requested_nude_likeness_base_remains_pending_without_reusing_old_rig(self):
        manifest = json.loads(CHARACTER_MANIFEST.read_text(encoding="utf-8"))
        authoring = manifest["live2d_authoring"]
        self.assertEqual(authoring["source_asset_id"], "zoeos-character-full-body-front-black-background")
        request = authoring["requested_likeness"]
        self.assertEqual(request["reference_set"], "zoeos-stylized-likeness-v1")
        self.assertEqual(request["reference_asset_ids"],
                         [identity for identity, _, _ in STYLIZED_UPLOADS])
        self.assertEqual(request["status"], "reference_only_awaiting_artwork")
        self.assertIs(request["nude_base_required"], True)
        for artifact in ("neutral_artwork", "layered_psd", "compiled_model"):
            self.assertIsNone(request[artifact])
        self.assertEqual(request["brief"], "character/live2d/STYLIZED_BASE_BRIEF.md")

    def test_character_sheet_preserves_the_uploaded_composite(self):
        sheets = [asset for asset in self.assets if asset["kind"] == "reference"]
        self.assertEqual(len(sheets), 1)
        sheet = sheets[0]
        self.assertEqual(sheet["id"], "zoeos-reference-live2d-character-sheet")
        raw = (APPROVED / sheet["filename"]).read_bytes()
        # Retain an independent digest of the original upload, so changing
        # both the image and registry checksum cannot hide a crop or re-encode.
        self.assertEqual(hashlib.sha256(raw).hexdigest(),
                         "c72f1995a21cbe14df5c82a718464aa33a220eec5899739323c8a392bedd8a46")
        with Image.open(io.BytesIO(raw)) as image:
            self.assertEqual(image.size, (1280, 960))

    def test_source_artwork_does_not_claim_compiled_live2d_readiness(self):
        self.assertEqual(self.registry["model"]["target"], "live2d")
        self.assertEqual(self.registry["model"]["status"], "source_artwork_registered")
        self.assertIsNone(self.registry["model"]["compiled_model"])
        for asset in self.assets:
            with self.subTest(asset=asset["id"]):
                binding = asset["binding"]
                self.assertIs(binding["runtime_ready"], False)
                self.assertEqual(binding["usage"], "authoring_reference")
                self.assertTrue(binding["semantic_part"])
                self.assertTrue(binding["layer_name"])
                self.assertIsInstance(binding["parameters"], list)
                self.assertTrue(binding["parameters"])
                self.assertEqual(len(set(binding["parameters"])), len(binding["parameters"]))
                for parameter in binding["parameters"]:
                    self.assertIsInstance(parameter, str)
                    self.assertTrue(parameter.strip())
                self.assertIn(asset["laterality"], {None, "left", "right"})
                if asset["laterality"]:
                    self.assertIn("inferred", asset["laterality_basis"].lower())

    def test_canonical_character_manifest_references_the_registered_assets(self):
        manifest = json.loads(CHARACTER_MANIFEST.read_text(encoding="utf-8"))
        reference = manifest["approved_asset_registry"]
        self.assertEqual((ROOT / reference["file"]).resolve(), REGISTRY.resolve())
        self.assertEqual(reference["url"], REGISTRY_URL)
        self.assertEqual(reference["registry_id"], self.registry["registry_id"])
        self.assertEqual(reference["unique_asset_count"], len(self.assets))
        self.assertEqual(reference["target"], self.registry["model"]["target"])
        self.assertIs(reference["compiled_model_ready"], False)
        entries = [entry for entry in manifest["reference_files"] if "asset_id" in entry]
        self.assertEqual(len(entries), len(self.assets))
        by_id = {entry["asset_id"]: entry for entry in entries}
        self.assertEqual(set(by_id), {asset["id"] for asset in self.assets})
        for asset in self.assets:
            with self.subTest(asset=asset["id"]):
                entry = by_id[asset["id"]]
                self.assertEqual(entry["file"], asset["filename"])
                self.assertEqual((ROOT / entry["path"]).resolve(),
                                 (APPROVED / asset["filename"]).resolve())
                self.assertEqual(entry["purpose"], asset["name"])


class ApprovedModelAssetHTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Importing the host does not start its CI poller or any provider calls.
        from zoeos_ui.server import ZoeHandler

        cls.http = ThreadingHTTPServer(("127.0.0.1", 0), ZoeHandler)
        cls.thread = Thread(target=cls.http.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.thread.join(timeout=5)
        cls.http.server_close()

    def request(self, path):
        connection = HTTPConnection("127.0.0.1", self.http.server_port, timeout=5)
        try:
            connection.request("GET", path)
            response = connection.getresponse()
            return response.status, response.headers, response.read()
        finally:
            connection.close()

    def test_registry_and_all_artwork_are_delivered_as_exact_bytes(self):
        status, headers, raw = self.request(REGISTRY_URL)
        self.assertEqual(status, 200)
        self.assertEqual(headers.get_content_type(), "application/json")
        self.assertEqual(raw, REGISTRY.read_bytes())
        assets = json.loads(raw)["assets"]
        self.assertEqual(len(assets), 54)
        for asset in assets:
            with self.subTest(asset=asset["id"]):
                status, headers, raw = self.request(asset["url"])
                self.assertEqual(status, 200)
                self.assertEqual(headers.get_content_type(), asset["mime_type"])
                self.assertEqual(int(headers["Content-Length"]), len(raw))
                self.assertEqual(raw, (APPROVED / asset["filename"]).read_bytes())
                self.assertEqual(hashlib.sha256(raw).hexdigest(), asset["sha256"])

    def test_gui_document_module_and_styles_are_served(self):
        status, headers, document = self.request("/")
        self.assertEqual(status, 200)
        self.assertEqual(headers.get_content_type(), "text/html")
        self.assertIn(b'id="modelAssetsPanel"', document)
        self.assertIn(b'id="modelAssetSelect"', document)
        self.assertIn(b'id="modelAssetPreview"', document)
        self.assertIn(b'/web/model-assets.js', document)
        self.assertIn(b'/web/model-assets.css', document)
        for route, expected_types in (
            ("/web/model-assets.js", {"text/javascript", "application/javascript"}),
            ("/web/model-assets.css", {"text/css"}),
        ):
            with self.subTest(route=route):
                status, headers, raw = self.request(route)
                self.assertEqual(status, 200)
                self.assertIn(headers.get_content_type(), expected_types)
                self.assertEqual(raw, (ROOT / "zoeos_ui" / route.removeprefix("/")).read_bytes())

    def test_artwork_route_rejects_traversal_to_the_system_manifest(self):
        status, _, raw = self.request("/assets/approved/../../../ZOEOS_SYSTEM_MANIFEST.json")
        self.assertEqual(status, 403)
        self.assertEqual(json.loads(raw)["error"], "forbidden")


if __name__ == "__main__":
    unittest.main()
