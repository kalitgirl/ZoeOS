"""Offline model-selection regressions; no video weights or GPU are needed."""
from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from Zoeanimation.model_presets import (
    MANIFEST_PATH,
    get_model_preset,
    load_model_presets,
    prepare_model_plan,
)
from Zoeanimation.preflight import inspect_environment
from zoe_animation import GenerationRequest, GeneratorRouter
from zoe_animation.router import RouteCandidate, installed_profile


SOURCE_ID = "KaliyaTGirl/Wan2.2_LightX2V_4Step_Uncensored-bucket"
SOURCE_URL = f"https://huggingface.co/buckets/{SOURCE_ID}"
PRESET_ID = "wan22_lightx2v_4step_uncensored"


class ModelPresetTests(unittest.TestCase):
    def setUp(self):
        self.router = GeneratorRouter()
        self.hardware = installed_profile(
            ["wan22", "comfyui", "ltx2", "liveportrait", "diffusers"],
            backend="cuda",
            vram_gb=24,
        )

    def request(self, task="image_to_video", **kwargs):
        return GenerationRequest(task=task, preferred_model=SOURCE_ID, **kwargs)

    def test_exact_source_and_preset_id_resolve_to_same_preset(self):
        by_source = get_model_preset(SOURCE_ID)
        by_id = get_model_preset(PRESET_ID)
        self.assertEqual(by_source, by_id)
        self.assertEqual(by_source.preset_id, PRESET_ID)
        self.assertEqual(by_source.source_id, SOURCE_ID)
        self.assertEqual(by_source.source_url, SOURCE_URL)
        self.assertNotIn("/resolve/main/", by_source.source_url)
        self.assertNotIn("/tree/main", by_source.source_url)

    def test_returned_presets_can_be_edited_without_changing_registry_or_plans(self):
        original_preset = get_model_preset(PRESET_ID)
        original_plan = prepare_model_plan(PRESET_ID, "image_to_video")
        for lookup_id in [PRESET_ID, SOURCE_ID]:
            with self.subTest(lookup_id=lookup_id):
                changed = get_model_preset(lookup_id)
                changed.source["id"] = "unrelated/bucket"
                changed.source["workflow"]["path"] = "unrelated.json"
                changed.weights[0]["filename"] = "unrelated.safetensors"
                changed.inference["stages"][0]["end_step"] = 999
                changed.inference["external_requirements"].clear()
                changed.inference["reference_workflow_models"].clear()
                changed.settings["steps"] = 999
                self.assertEqual(get_model_preset(PRESET_ID), original_preset)
                self.assertEqual(get_model_preset(SOURCE_ID), original_preset)
                self.assertEqual(prepare_model_plan(PRESET_ID, "image_to_video"), original_plan)

    def test_model_and_bridge_imports_share_registry_in_either_order(self):
        imports = [
            "import Zoeanimation.model_presets\nimport zoe_animation",
            "import zoe_animation\nimport Zoeanimation.model_presets",
        ]
        for import_order in imports:
            with self.subTest(import_order=import_order):
                result = subprocess.run(
                    [sys.executable, "-c", import_order + "\n" + (
                        "from Zoeanimation.upstream import UPSTREAMS\n"
                        "from zoe_animation.upstream import UPSTREAMS as bridge_upstreams\n"
                        "assert UPSTREAMS is bridge_upstreams is zoe_animation.UPSTREAMS\n"
                        f"assert zoe_animation.get_model_preset({PRESET_ID!r}).adapter_ids == ('comfyui',)\n"
                    )],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_pinned_model_routes_both_supported_tasks(self):
        for task in ["image_to_video", "text_to_video"]:
            with self.subTest(task=task):
                candidates = self.router.candidates(self.request(task), self.hardware)
                self.assertEqual({item.adapter_id for item in candidates}, {"comfyui"})
                self.assertTrue(all(item.model_id == PRESET_ID for item in candidates))
                chosen = self.router.select(self.request(task), self.hardware)
                self.assertEqual(chosen.adapter_id, "comfyui")
                self.assertEqual(chosen.model_id, PRESET_ID)

    def test_each_declared_backend_can_route_the_requested_model(self):
        for adapter in get_model_preset(PRESET_ID).adapter_ids:
            with self.subTest(adapter=adapter):
                hardware = installed_profile([adapter], vram_gb=24)
                chosen = self.router.select(self.request(), hardware)
                self.assertEqual(chosen.adapter_id, adapter)
                self.assertEqual(chosen.model_id, PRESET_ID)

    def test_compatible_backend_preference_is_honoured(self):
        chosen = self.router.select(self.request(preferred_adapter="comfyui"), self.hardware)
        self.assertEqual(chosen.adapter_id, "comfyui")
        self.assertEqual(chosen.model_id, PRESET_ID)

    def test_custom_workflow_preserves_content_task_and_pinned_model(self):
        request = self.request(custom_workflow=True)
        chosen = self.router.select(request, self.hardware)
        self.assertEqual(chosen.adapter_id, "comfyui")
        self.assertEqual(chosen.model_id, PRESET_ID)

    def test_conflicting_backend_preference_rejects(self):
        for adapter in ["wan22", "ltx2", "hunyuanvideo"]:
            with self.subTest(adapter=adapter):
                with self.assertRaises(ValueError):
                    self.router.candidates(self.request(preferred_adapter=adapter), self.hardware)

    def test_pinned_model_never_falls_back_to_unrelated_backend(self):
        for adapters in [[], ["wan22"], ["ltx2"], ["diffusers", "liveportrait"]]:
            with self.subTest(adapters=adapters):
                hardware = installed_profile(adapters, vram_gb=24)
                self.assertEqual(self.router.fallback_chain(self.request(), hardware), ())
                with self.assertRaises(RuntimeError):
                    self.router.select(self.request(), hardware)

    def test_registered_model_does_not_count_as_installed_adapter(self):
        hardware = installed_profile([PRESET_ID, SOURCE_ID], vram_gb=24)
        self.assertTrue(hardware.installed_inventory_known)
        self.assertEqual(hardware.installed_adapters, frozenset())
        with self.assertRaises(RuntimeError):
            self.router.select(self.request(), hardware)

    def test_hardware_checks_still_apply_to_named_model(self):
        hardware = installed_profile(["comfyui"], vram_gb=2)
        self.assertEqual(self.router.candidates(self.request(), hardware), [])
        with self.assertRaises(RuntimeError):
            self.router.select(self.request(), hardware)

    def test_unknown_model_rejects_instead_of_selecting_default(self):
        with self.assertRaises(ValueError):
            get_model_preset("missing-model")
        with self.assertRaises(ValueError):
            self.router.select(
                GenerationRequest(task="image_to_video", preferred_model="missing-model"),
                self.hardware,
            )

    def test_unsupported_task_has_no_model_fallback(self):
        for task in ["portrait_animation", "video_to_video", "custom_workflow"]:
            with self.subTest(task=task):
                request = self.request(task)
                self.assertEqual(self.router.candidates(request, self.hardware), [])
                with self.assertRaises(RuntimeError):
                    self.router.select(request, self.hardware)
                with self.assertRaises(ValueError):
                    prepare_model_plan(SOURCE_ID, task)

    def test_unpinned_routing_keeps_existing_defaults(self):
        cases = [
            (GenerationRequest(task="portrait_animation"), "liveportrait"),
            (GenerationRequest(task="image_to_video", audio=True), "ltx2"),
            (GenerationRequest(task="image_to_video", quality="high"), "wan22"),
            (GenerationRequest(task="text_to_video", custom_workflow=True), "comfyui"),
        ]
        for request, adapter in cases:
            with self.subTest(request=request):
                chosen = self.router.select(request, self.hardware)
                self.assertEqual(chosen.adapter_id, adapter)
                self.assertIsNone(chosen.model_id)

    def test_existing_positional_request_and_candidate_calls_remain_valid(self):
        request = GenerationRequest("image_to_video", "high", True, False, False, "wan22", True)
        self.assertTrue(request.territory_override_confirmed)
        self.assertIsNone(request.preferred_model)
        self.assertIsNone(RouteCandidate("wan22", 1, ("existing",)).model_id)

    def test_plan_contains_both_external_lora_stages_and_recorded_settings(self):
        plan = prepare_model_plan(PRESET_ID, "image_to_video")
        self.assertEqual(plan["adapter_id"], "comfyui")
        self.assertEqual(plan["base_model"], "Wan-AI/Wan2.2-I2V-A14B")
        weights = {weight["stage"]: weight for weight in plan["weights"]}
        self.assertEqual(set(weights), {"high_noise", "low_noise"})
        self.assertEqual(len(plan["weights"]), 2)
        self.assertEqual(weights["high_noise"]["filename"], "Wan2.2_LightX2V_high_n54vv.safetensors")
        self.assertEqual(weights["low_noise"]["filename"], "Wan2.2_LightX2V_low_n54vv.safetensors")
        for stage, weight in weights.items():
            with self.subTest(stage=stage):
                self.assertTrue(weight["filename"].endswith(".safetensors"))
                self.assertEqual(weight["size_bytes"], 1_245_752_600)
                self.assertEqual(weight["strength"], 1.0)
                self.assertEqual(weight["target_directory"], "models/loras")
                self.assertEqual(weight["download_url"], f"{SOURCE_URL}/resolve/{weight['filename']}")
                self.assertNotIn("/resolve/main/", weight["download_url"])
        self.assertEqual(plan["settings"]["steps"], 4)
        self.assertEqual(plan["settings"]["cfg"], 1.0)
        self.assertEqual(plan["settings"]["sampler"], "dpmpp_2m_sde")
        self.assertEqual(plan["settings"]["scheduler"], "sgm_uniform")
        stages = plan["inference"]["stages"]
        self.assertEqual(
            [
                (stage["stage"], stage["start_step"], stage["end_step"], stage["add_noise"], stage["return_with_leftover_noise"])
                for stage in stages
            ],
            [("high_noise", 0, 2, True, True), ("low_noise", 2, 4, False, False)],
        )
        self.assertEqual(plan["setup"]["status"], "needs_setup")
        self.assertTrue(plan["setup"]["requirements"])
        self.assertEqual(plan["validation"]["status"], "needs_validation")
        self.assertTrue(plan["validation"]["checks"])

    def test_text_to_video_plan_does_not_claim_reference_i2v_workflow_is_validated(self):
        plan = prepare_model_plan(PRESET_ID, "text_to_video")
        self.assertIsNone(plan["base_model"])
        self.assertFalse(plan["generation_ready"])
        self.assertEqual(plan["validation"]["status"], "needs_validation")

    def test_returned_plan_can_be_edited_without_changing_future_plans(self):
        original = prepare_model_plan(PRESET_ID, "image_to_video")
        changed = prepare_model_plan(PRESET_ID, "image_to_video")
        changed["source"]["test_mutation"] = True
        changed["weights"][0]["filename"] = "unrelated.safetensors"
        changed["settings"]["steps"] = 999
        changed["setup"]["requirements"].clear()
        self.assertEqual(prepare_model_plan(PRESET_ID, "image_to_video"), original)

    def test_model_registration_does_not_promote_dependency_preflight(self):
        report = inspect_environment("wan22")
        self.assertEqual(report.status, "needs_validation")
        self.assertFalse(report.to_dict()["generation_ready"])

    def test_plan_rejects_incompatible_backend(self):
        for adapter in ["wan22", "ltx2"]:
            with self.subTest(adapter=adapter):
                with self.assertRaises(ValueError):
                    prepare_model_plan(SOURCE_ID, "image_to_video", adapter_id=adapter)

    def test_plan_is_read_only_and_never_loads_runtime(self):
        model_modules = {"torch", "diffusers", "transformers", "wan", "comfy"}
        before = {name for name in sys.modules if name.split(".")[0] in model_modules}
        with patch("socket.create_connection", side_effect=AssertionError("network")), patch(
            "urllib.request.urlopen", side_effect=AssertionError("network")
        ), patch("subprocess.Popen", side_effect=AssertionError("subprocess")):
            plan = prepare_model_plan(SOURCE_ID, "image_to_video")
        after = {name for name in sys.modules if name.split(".")[0] in model_modules}
        self.assertEqual(before, after)
        self.assertFalse(plan["generation_ready"])
        self.assertFalse(plan["state_modified"])
        self.assertIn(plan["status"], {"needs_setup", "needs_validation"})
        self.assertEqual(json.loads(json.dumps(plan))["preset_id"], PRESET_ID)

    def test_malformed_or_duplicated_registry_rejects(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "presets.json"
            for contents in ["{", "[]", '{"schema_version":1,"schema_version":1}']:
                with self.subTest(contents=contents):
                    path.write_text(contents, encoding="utf-8")
                    with self.assertRaises((ValueError, RuntimeError)):
                        load_model_presets(path)

    def test_manifest_rejects_unknown_adapters_instead_of_deferring_to_routing(self):
        original = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "presets.json"
            for adapters in [["wan2"], ["comfyui", "wan2"]]:
                with self.subTest(adapters=adapters):
                    manifest = copy.deepcopy(original)
                    manifest["presets"][PRESET_ID]["adapter_ids"] = adapters
                    path.write_text(json.dumps(manifest), encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, "Unknown model preset adapter IDs: wan2"):
                        load_model_presets(path)

    def test_bucket_id_cannot_change_the_resolve_url_path(self):
        original = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "presets.json"
            for source_id in ["owner/bucket?query", "owner/bucket#fragment", "owner/bucket%2Fother", "owner\\name/bucket", "owner/buc\x00ket"]:
                with self.subTest(source_id=source_id):
                    manifest = copy.deepcopy(original)
                    preset = manifest["presets"][PRESET_ID]
                    source = preset["source"]
                    source["id"] = source_id
                    source["url"] = f"https://huggingface.co/buckets/{source_id}"
                    source["workflow"]["url"] = f"{source['url']}/resolve/{source['workflow']['path']}"
                    for weight in preset["weights"]:
                        weight["download_url"] = f"{source['url']}/resolve/{weight['filename']}"
                        weight["hf_uri"] = f"hf://buckets/{source_id}/{weight['filename']}"
                    path.write_text(json.dumps(manifest), encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, "source.id must identify an owner and bucket"):
                        load_model_presets(path)

    def test_manifest_rejects_nul_paths_before_exposing_a_preparation_plan(self):
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        manifest["presets"][PRESET_ID]["weights"][0]["target_directory"] = "models/lo\x00ras"
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "presets.json"
            path.write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "weight.target_directory must be a relative path"):
                load_model_presets(path)

    def test_resolve_urls_encode_artifact_and_workflow_filenames(self):
        original = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        cases = [
            ("weight", "high#noise?.safetensors", "high%23noise%3F.safetensors"),
            ("workflow", "reference workflows/workflow#one.json", "reference%20workflows/workflow%23one.json"),
        ]
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "presets.json"
            for kind, filename, encoded in cases:
                with self.subTest(kind=kind):
                    manifest = copy.deepcopy(original)
                    preset = manifest["presets"][PRESET_ID]
                    if kind == "weight":
                        entry = preset["weights"][0]
                        entry["filename"] = filename
                        entry["hf_uri"] = f"hf://buckets/{SOURCE_ID}/{filename}"
                        url_key = "download_url"
                    else:
                        entry = preset["source"]["workflow"]
                        entry["path"] = filename
                        url_key = "url"
                    entry[url_key] = f"{SOURCE_URL}/resolve/{filename}"
                    path.write_text(json.dumps(manifest), encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, "URL does not match"):
                        load_model_presets(path)
                    entry[url_key] = f"{SOURCE_URL}/resolve/{encoded}"
                    path.write_text(json.dumps(manifest), encoding="utf-8")
                    loaded = load_model_presets(path)[PRESET_ID]
                    self.assertEqual(
                        loaded.weights[0]["filename"] if kind == "weight" else loaded.source["workflow"]["path"],
                        filename,
                    )

    def test_incomplete_or_misordered_pair_and_sampling_gap_reject(self):
        original = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "presets.json"
            for change in ["missing_low", "reversed_weights", "sampling_gap", "model_repository_url"]:
                with self.subTest(change=change):
                    manifest = copy.deepcopy(original)
                    preset = manifest["presets"][PRESET_ID]
                    if change == "missing_low":
                        preset["weights"].pop()
                    elif change == "reversed_weights":
                        preset["weights"].reverse()
                    elif change == "sampling_gap":
                        preset["inference"]["stages"][1]["start_step"] = 3
                    else:
                        preset["source"]["url"] = f"https://huggingface.co/{SOURCE_ID}"
                    path.write_text(json.dumps(manifest), encoding="utf-8")
                    with self.assertRaises(ValueError):
                        load_model_presets(path)


if __name__ == "__main__":
    unittest.main(verbosity=2)
