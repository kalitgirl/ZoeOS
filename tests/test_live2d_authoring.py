"""Decode the actual layered draft and verify authoring/preview contracts."""
import copy
import hashlib
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import sys
from threading import Thread
import unittest

from PIL import Image, ImageChops


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "zoeos_ui/assets/live2d/zoe/authoring.json"
PACKAGE_URL = "/assets/live2d/zoe/authoring.json"
sys.path.insert(0, str(ROOT))
from scripts.validate_live2d_authoring import (  # noqa: E402
    AuthoringValidationError, resolve_asset, rgba_error,
    semantic_snapshots, validate_layer_artwork, validate_provenance_and_artifacts,
    validate_psd, validate_structure,
)


class Live2DAuthoringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.package = json.loads(PACKAGE.read_text(encoding="utf-8"))
        cls.snapshots = semantic_snapshots(ROOT)

    def test_draft_schema_hierarchy_meshes_and_real_semantic_bindings(self):
        report = validate_structure(self.package, self.snapshots)
        self.assertEqual(report["layers"], len(self.package["layers"]))
        self.assertGreater(report["layers"], 15)
        self.assertGreater(report["parameters"], 10)
        self.assertIs(report["compiled_model_ready"], False)
        self.assertEqual((self.package["canvas"]["width"], self.package["canvas"]["height"]), (450, 1024))

    def test_source_and_exported_artifact_checksums_match_real_files(self):
        paths = validate_provenance_and_artifacts(self.package, ROOT)
        self.assertEqual(set(paths), {"psd", "composite"})
        canonical = next(source for source in self.package["sources"]
                         if source["id"] == "zoeos-character-full-body-front-black-background")
        self.assertEqual(canonical["file"],
                         "zoeos_ui/assets/approved/zoeos-character-full-body-front-black-background.jpg")
        self.assertEqual(canonical["crop"], [215, 200, 450, 1024])
        self.assertEqual(canonical["sha256"],
                         "f159f75688aa01b8020a4dc337c6cd58b171fb0e00d62b2a4cab6be15f84bed5")
        self.assertTrue(canonical.get("background_removal"))
        canonical_path = ROOT / canonical["file"]
        self.assertEqual(canonical["sha256"], hashlib.sha256(canonical_path.read_bytes()).hexdigest())
        self.assertEqual((ROOT / "character/live2d/authoring.json").read_bytes(), PACKAGE.read_bytes())

    def test_transparent_layer_pixels_reconstruct_the_published_neutral_preview(self):
        images, composed = validate_layer_artwork(self.package, ROOT)
        self.assertEqual(len(images), len(self.package["layers"]))
        path = resolve_asset(self.package["artifacts"]["composite"]["url"], ROOT, ".png")
        with Image.open(path) as neutral:
            neutral.load()
            self.assertEqual(neutral.mode, "RGBA")
            self.assertEqual(neutral.size, (450, 1024))
            self.assertLessEqual(rgba_error(composed, neutral), 1)
        self.assertEqual(composed.getchannel("A").getextrema(), (0, 255))
        self.assertGreater(sum(value > 0 for value in composed.getchannel("A").getdata()), 90000)
        occupied = Image.new("L", composed.size)
        for identity, image in images.items():
            alpha = image.getchannel("A")
            self.assertEqual(ImageChops.multiply(occupied, alpha).getextrema()[1], 0,
                             f"source cutout {identity} duplicates painted pixels from another layer")
            occupied = ImageChops.lighter(occupied, alpha)

    def test_cutouts_keep_the_original_painted_foreground_at_neutral(self):
        _, composed = validate_layer_artwork(self.package, ROOT)
        source = next(source for source in self.package["sources"]
                      if source["id"] == "zoeos-character-full-body-front-black-background")
        x, y, width, height = source["crop"]
        with Image.open(ROOT / source["file"]) as image:
            crop = image.convert("RGB").crop((x, y, x + width, y + height))
        compared, changed, lost = 0, 0, 0
        for original, extracted in zip(crop.getdata(), composed.getdata()):
            # Connected dark exterior pixels are the supplied black backdrop.
            # Colored interiors must retain coverage and original RGB values.
            if max(original) < 50:
                continue
            compared += 1
            if extracted[3] < 250:
                lost += 1
            if max(abs(a - b) for a, b in zip(original, extracted[:3])) > 2:
                changed += 1
        self.assertGreater(compared, 90000)
        self.assertLess(lost / compared, .003, "layer cuts omit painted character pixels")
        self.assertLess(changed / compared, .003, "cutouts alter the neutral painted identity")
        # Global black removal would erase her pupils and choker. These dark
        # regions are enclosed by skin/hair and must survive border flood fill.
        for label, box in (("eyes", (160, 118, 287, 162)),
                           ("choker", (185, 200, 257, 234))):
            dark = retained = 0
            for original, extracted in zip(crop.crop(box).getdata(), composed.crop(box).getdata()):
                if max(original) < 65:
                    dark += 1
                    retained += extracted[3] == 255
            self.assertGreater(dark, 10, f"{label} test must sample actual dark painted pixels")
            self.assertGreater(retained / dark, .95, f"background removal erases the {label}")

    def test_layered_psd_independently_decodes_the_actual_named_pixel_layers(self):
        images, _ = validate_layer_artwork(self.package, ROOT)
        path = resolve_asset(self.package["artifacts"]["psd"]["url"], ROOT, ".psd")
        report = validate_psd(path, self.package, images)
        self.assertEqual(report["psd_layers_decoded"], len(self.package["layers"]))

    def test_head_silhouette_pixels_are_not_owned_by_the_torso_layer(self):
        images, _ = validate_layer_artwork(self.package, ROOT)
        torso = images["Body_Torso"].getchannel("A")
        self.assertIsNone(torso.crop((0, 0, 450, 207)).getbbox(),
                          "torso cuts must not leave a stationary head outline during head motion")
        self.assertIsNotNone(images["Hair_Front"].getchannel("A").crop((0, 0, 450, 207)).getbbox())

    def test_all_published_parameter_limits_keep_actual_preview_geometry_valid(self):
        program = """
const fs = require('node:fs');
const {createState, matrixFor} = require('./zoeos_ui/web/live2d-authoring.js');
const m = JSON.parse(fs.readFileSync('./zoeos_ui/assets/live2d/zoe/authoring.json'));
const state = createState(m);
let checked = 0;
function check(neutral = false) {
  const snapshot = state.snapshot();
  for (const layer of m.layers) {
    const {matrix: a, opacity} = matrixFor(m, snapshot, layer.id);
    if (!a.every(Number.isFinite) || !Number.isFinite(opacity) || opacity < 0 || opacity > 1)
      throw new Error(`nonfinite transform or invalid opacity: ${layer.id}`);
    if (a[0] * a[3] - a[1] * a[2] <= 1e-9)
      throw new Error(`collapsed or inverted mesh transform: ${layer.id}`);
    if (neutral && a.some((v, i) => Math.abs(v - [1, 0, 0, 1, 0, 0][i]) > 1e-9))
      throw new Error(`neutral parameter defaults change the artwork: ${layer.id}`);
    for (const [x, y] of layer.mesh.vertices)
      if (![a[0]*x+a[2]*y+a[4], a[1]*x+a[3]*y+a[5]].every(Number.isFinite))
        throw new Error(`nonfinite transformed vertex: ${layer.id}`);
    checked++;
  }
}
check(true);
for (const parameter of m.parameters) {
  for (const value of [parameter.min, parameter.max, ...parameter.keyforms.map(k => k.value)]) {
    state.reset(); state.setParameter(parameter.id, value); check();
  }
}
for (const limit of ['min', 'max']) {
  state.reset(); m.parameters.forEach(p => state.setParameter(p.id, p[limit])); check();
}
process.stdout.write(JSON.stringify({checked}));
"""
        result = subprocess.run(["node", "-e", program], cwd=ROOT, check=True,
                                capture_output=True, text=True, timeout=15)
        self.assertGreater(json.loads(result.stdout)["checked"], len(self.package["layers"]) * 20)

    def test_corrupted_authored_geometry_and_controls_are_rejected(self):
        def cycle(package):
            package["deformers"][0]["parent"] = package["deformers"][0]["id"]

        def mesh_index(package):
            package["layers"][0]["mesh"]["triangles"][0][0] = 1000000

        def missing_neutral(package):
            parameter = package["parameters"][0]
            parameter["keyforms"] = [key for key in parameter["keyforms"]
                                     if key["value"] != parameter["default"]]

        def object_source(package):
            package["parameters"][0]["source"] = {"path": "pose.left.world", "scale": 1, "offset": 0}

        def false_export(package):
            package["compiled_model"] = "zoe.moc3"

        for label, corrupt in (("cyclic parent", cycle), ("bad triangle", mesh_index),
                               ("missing neutral keyform", missing_neutral),
                               ("object as scalar input", object_source), ("false compiled status", false_export)):
            with self.subTest(fault=label):
                package = copy.deepcopy(self.package)
                corrupt(package)
                with self.assertRaises(AuthoringValidationError):
                    validate_structure(package, self.snapshots)


class Live2DAuthoringHTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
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

    def test_actual_authoring_manifest_layers_and_editable_exports_are_served(self):
        status, headers, raw = self.request(PACKAGE_URL)
        self.assertEqual(status, 200)
        self.assertEqual(headers.get_content_type(), "application/json")
        self.assertEqual(raw, PACKAGE.read_bytes())
        package = json.loads(raw)
        urls = [(layer["url"], "image/png") for layer in package["layers"]]
        urls.extend((artifact["url"], "image/png" if kind == "composite" else None)
                    for kind, artifact in package["artifacts"].items())
        for url, expected_mime in urls:
            with self.subTest(url=url):
                status, headers, raw = self.request(url)
                self.assertEqual(status, 200)
                if expected_mime:
                    self.assertEqual(headers.get_content_type(), expected_mime)
                self.assertEqual(int(headers["Content-Length"]), len(raw))
                self.assertEqual(raw, resolve_asset(url, ROOT).read_bytes())

    def test_gui_embeds_the_layered_authoring_view_and_loads_its_real_scripts(self):
        status, _, document = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn(b'id="live2DAuthoringPanel"', document)
        self.assertIn(b'Production authoring pending', document)
        self.assertIn(b'Download earlier Cubism draft project', document)
        for route, mime_types in (
            ("/web/live2d-authoring.js", {"text/javascript", "application/javascript"}),
            ("/web/live2d-authoring.css", {"text/css"}),
        ):
            with self.subTest(route=route):
                self.assertIn(route.encode(), document)
                status, headers, raw = self.request(route)
                self.assertEqual(status, 200)
                self.assertIn(headers.get_content_type(), mime_types)
                self.assertEqual(raw, (ROOT / "zoeos_ui" / route.lstrip("/")).read_bytes())

    def test_earlier_cubism_downloads_match_qualified_bytes_and_preserve_pending_likeness(self):
        canonical = json.loads((ROOT / "character/ZoeOS_Character_Manifest_v1.0.json").read_text())
        authoring = canonical["live2d_authoring"]
        draft = authoring["draft_export"]
        self.assertIs(draft["activation_ready"], False)
        self.assertIs(draft["artwork_ready"], False)
        self.assertIs(draft["latest_likeness"], False)
        self.assertIsNone(authoring["requested_likeness"]["compiled_model"])
        self.assertIsNone(authoring["requested_likeness"]["layered_psd"])
        status, _, raw = self.request(draft["qualification_url"])
        self.assertEqual(status, 200)
        qualification = json.loads(raw)
        self.assertIs(qualification["activation_ready"], False)
        self.assertEqual(qualification["source_authoring"]["sha256"],
                         hashlib.sha256(PACKAGE.read_bytes()).hexdigest())
        directory = draft["qualification_url"].rsplit("/", 1)[0] + "/"
        for artifact in qualification["artifacts"]:
            with self.subTest(artifact=artifact["file"]):
                status, _, content = self.request(directory + artifact["file"])
                self.assertEqual(status, 200)
                self.assertEqual(len(content), artifact["bytes"])
                self.assertEqual(hashlib.sha256(content).hexdigest(), artifact["sha256"])
        status, _, raw = self.request(draft["model_url"])
        self.assertEqual(status, 200)
        model = json.loads(raw)
        for texture, source in zip(model["FileReferences"]["Textures"],
                                   json.loads(PACKAGE.read_bytes())["layers"], strict=True):
            with self.subTest(texture=texture):
                status, _, content = self.request(directory + texture)
                self.assertEqual(status, 200)
                self.assertEqual(hashlib.sha256(content).hexdigest(), source["sha256"])


if __name__ == "__main__":
    unittest.main()
