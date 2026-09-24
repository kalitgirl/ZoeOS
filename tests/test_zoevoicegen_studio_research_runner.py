from __future__ import annotations
import json
from pathlib import Path
import struct
import tempfile
import unittest
import wave

from modules.ZoeVoiceGen.research_runner import ResearchRunner


def write_wav(path, values, rate=16000):
    with wave.open(str(path), "wb") as out:
        out.setparams((1, 2, rate, len(values), "NONE", "not compressed"))
        out.writeframes(struct.pack(f"<{len(values)}h", *values))


class FakeVoiceRunner:
    def __init__(self, root, ready=True):
        self.audio_root = root / "audio"; self.audio_root.mkdir()
        self.ready = ready
        self.calls = []

    def operation_ready(self, operation):
        return self.ready and operation in {"voice_isolation", "voice_conversion"}

    def health(self):
        return {"ok": self.ready, "backend": "fixture", "version": "fixture-v1",
                "engine": "fixture-engine", "operations": {
                    "voice_isolation": {"ready": self.ready},
                    "voice_conversion": {"ready": self.ready}}}

    def artifact_path(self, artifact_id):
        path = self.audio_root / f"{artifact_id}.wav"
        return path if path.exists() else None

    def isolate(self, source_audio, **settings):
        self.calls.append(("voice_isolation", Path(source_audio), settings))
        artifact = "voice_isolation_fixture"
        write_wav(self.audio_root / f"{artifact}.wav", [1100, -900, 900, -1100])
        return {"ok": True, "artifact_id": artifact, "operation": "voice_isolation"}

    def convert(self, source_audio, *, target_reference=None, **settings):
        self.calls.append(("voice_conversion", Path(source_audio), Path(target_reference), settings))
        artifact = "voice_conversion_fixture"
        write_wav(self.audio_root / f"{artifact}.wav", [100, -100, 100, -100])
        return {"ok": True, "artifact_id": artifact, "operation": "voice_conversion"}


class ResearchRunnerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.reference = self.root / "reference.wav"
        self.mixture = self.root / "mixture.wav"
        self.target = self.root / "target.wav"
        write_wav(self.reference, [1000, -1000, 1000, -1000])
        write_wav(self.mixture, [2000, 0, 0, -2000])
        write_wav(self.target, [500, -500, 500, -500])

    def tearDown(self):
        self.tmp.cleanup()

    def test_isolation_run_executes_backend_and_persists_evidence_and_report(self):
        backend = FakeVoiceRunner(self.root)
        runner = ResearchRunner(backend, self.root / "research")
        result = runner.run_isolation("case1", self.mixture, self.reference)
        self.assertEqual(backend.calls[0][0], "voice_isolation")
        self.assertEqual(result["status"], "measured")
        self.assertAlmostEqual(result["metrics"]["si_sdri_db"], 20.0)
        evidence = json.loads(Path(result["evidence_path"]).read_text())
        report = json.loads(Path(result["report_path"]).read_text())
        self.assertEqual(evidence["schema"], "zoevoicegen.research_run_evidence.v1")
        self.assertEqual(evidence["operation"], "voice_isolation")
        self.assertEqual(report["evidence_sha256"], result["evidence_sha256"])
        self.assertFalse(report["production_ready"])

    def test_unready_isolation_backend_fails_closed_without_artifacts(self):
        runner = ResearchRunner(FakeVoiceRunner(self.root, ready=False), self.root / "research")
        with self.assertRaisesRegex(RuntimeError, "research_backend_not_ready:voice_isolation"):
            runner.run_isolation("case1", self.mixture, self.reference)
        self.assertFalse((self.root / "research").exists())

    def test_vc_run_records_not_run_identity_without_embedding_backend(self):
        backend = FakeVoiceRunner(self.root)
        runner = ResearchRunner(backend, self.root / "research")
        result = runner.run_voice_conversion("case2", self.mixture, self.target)
        self.assertEqual(backend.calls[0][0], "voice_conversion")
        self.assertEqual(result["status"], "incomplete")
        self.assertEqual(result["identity"]["status"], "not_run")
        self.assertEqual(result["identity"]["reason"], "embedding_backend_not_configured")
        self.assertTrue(Path(result["report_path"]).is_file())

    def test_vc_identity_is_measured_when_embedding_provider_is_explicit(self):
        backend = FakeVoiceRunner(self.root)
        vectors = {
            self.mixture.resolve(): [1.0, 0.0],
            self.target.resolve(): [0.0, 1.0],
            (backend.audio_root / "voice_conversion_fixture.wav").resolve(): [0.0, 1.0],
        }
        def embed(path):
            return vectors[Path(path).resolve()]
        runner = ResearchRunner(backend, self.root / "research", embedding_provider=embed,
                                embedding_backend={"name": "fixture-embedder", "revision": "fixture-v1"})
        result = runner.run_voice_conversion("case3", self.mixture, self.target)
        self.assertEqual(result["status"], "measured")
        self.assertEqual(result["identity"]["target_cosine"], 1.0)
        self.assertEqual(result["identity"]["source_cosine"], 0.0)
        self.assertFalse(result["identity"]["anonymity_verified"])

    def test_case_ids_cannot_escape_research_root(self):
        runner = ResearchRunner(FakeVoiceRunner(self.root), self.root / "research")
        with self.assertRaises(ValueError):
            runner.run_isolation("../escape", self.mixture, self.reference)


class BatchResearchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.reference = self.root / "reference.wav"
        self.mixture = self.root / "mixture.wav"
        self.target = self.root / "target.wav"
        write_wav(self.reference, [1000, -1000, 1000, -1000])
        write_wav(self.mixture, [2000, 0, 0, -2000])
        write_wav(self.target, [500, -500, 500, -500])

    def tearDown(self):
        self.tmp.cleanup()

    def test_batch_runs_cases_and_writes_aggregate_summary(self):
        backend = FakeVoiceRunner(self.root)
        runner = ResearchRunner(backend, self.root / "research")
        manifest = {"schema": "zoevoicegen.research_batch.v1", "cases": [
            {"case_id":"iso1", "operation":"voice_isolation",
             "mixture_audio":str(self.mixture), "reference_audio":str(self.reference)},
            {"case_id":"vc1", "operation":"voice_conversion",
             "source_audio":str(self.mixture), "target_reference":str(self.target)}
        ]}
        result = runner.run_batch(manifest)
        self.assertEqual(result["schema"], "zoevoicegen.research_batch_report.v1")
        self.assertEqual(result["counts"], {"total":2, "measured":1, "incomplete":1, "failed":0})
        self.assertAlmostEqual(result["aggregate"]["isolation"]["mean_si_sdri_db"], 20.0)
        self.assertEqual(result["aggregate"]["identity"]["measured_count"], 0)
        self.assertFalse(result["production_ready"])
        self.assertTrue(Path(result["summary_path"]).is_file())

    def test_batch_preserves_failed_case_instead_of_averaging_it_away(self):
        backend = FakeVoiceRunner(self.root)
        original = backend.isolate
        def isolate(source_audio, **settings):
            if settings.get("force_failure"):
                raise RuntimeError("fixture_failure")
            return original(source_audio, **settings)
        backend.isolate = isolate
        runner = ResearchRunner(backend, self.root / "research")
        result = runner.run_batch({"schema":"zoevoicegen.research_batch.v1", "cases":[
            {"case_id":"good", "operation":"voice_isolation", "mixture_audio":str(self.mixture),
             "reference_audio":str(self.reference)},
            {"case_id":"bad", "operation":"voice_isolation", "mixture_audio":str(self.mixture),
             "reference_audio":str(self.reference), "settings":{"force_failure":True}}
        ]})
        self.assertEqual(result["counts"]["failed"], 1)
        self.assertEqual(result["status"], "failed")
        bad = next(case for case in result["cases"] if case["case_id"] == "bad")
        self.assertEqual(bad["status"], "failed")
        self.assertIn("fixture_failure", bad["error"])
        self.assertEqual(result["aggregate"]["isolation"]["measured_count"], 1)

    def test_batch_rejects_duplicate_ids_and_unknown_operations_before_execution(self):
        backend = FakeVoiceRunner(self.root)
        runner = ResearchRunner(backend, self.root / "research")
        for cases in [
            [{"case_id":"same","operation":"voice_isolation","mixture_audio":"x","reference_audio":"y"},
             {"case_id":"same","operation":"voice_isolation","mixture_audio":"x","reference_audio":"y"}],
            [{"case_id":"bad","operation":"delete_everything"}]
        ]:
            with self.subTest(cases=cases), self.assertRaises(ValueError):
                runner.run_batch({"schema":"zoevoicegen.research_batch.v1","cases":cases})
        self.assertEqual(backend.calls, [])


if __name__ == "__main__":
    unittest.main()
