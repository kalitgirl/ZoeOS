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


class ApprovedModelAssetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
        cls.assets = cls.registry["assets"]

    def test_registry_has_unique_named_artwork_and_layers(self):
        self.assertEqual(self.registry["schema_version"], 1)
        self.assertTrue(self.registry["registry_id"])
        self.assertEqual(len(self.assets), 25)
        for field in ("id", "filename", "name", "sha256"):
            values = [asset[field] for asset in self.assets]
            self.assertEqual(len(set(values)), 25, field)
        layers = [asset["binding"]["layer_name"] for asset in self.assets]
        self.assertEqual(len(set(layers)), 25)
        self.assertEqual(Counter(asset["kind"] for asset in self.assets),
                         {"anatomy": 14, "character": 10, "reference": 1})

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
                    self.assertIn(background, {"white", "black", "mixed", "peach-studio"})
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
        self.assertEqual(set(sources), expected)
        self.assertEqual(len(sources), 26)
        self.assertEqual(sources[(1, 10)], sources[(2, 6)])
        self.assertEqual(sorted(Counter(sources.values()).values()), [1] * 24 + [2])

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
        self.assertEqual(len(assets), 25)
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
