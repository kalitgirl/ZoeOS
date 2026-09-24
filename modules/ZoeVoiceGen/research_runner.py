"""Execute bounded ZoeVoiceGen research runs against configured local backends.

This orchestrator records what actually ran and delegates numerical measurements to
research_eval. It never changes runtime readiness or promotes production quality.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import time

from .research_eval import identity_metrics, isolation_from_wavs

EVIDENCE_SCHEMA = "zoevoicegen.research_run_evidence.v1"
REPORT_SCHEMA = "zoevoicegen.research_run_report.v1"
_CASE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _canonical(value: dict) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _atomic_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False), encoding="utf-8")
    temporary.replace(path)


class ResearchRunner:
    """Run isolation/VC experiments using an already configured ZoeVoiceGen runner."""

    def __init__(self, voice_runner, output_root, *, embedding_provider=None, embedding_backend=None):
        self.voice = voice_runner
        self.output_root = Path(output_root)
        self.embedding_provider = embedding_provider
        self.embedding_backend = embedding_backend
        if (embedding_provider is None) != (embedding_backend is None):
            raise ValueError("embedding_provider_and_backend_must_be_configured_together")
        if embedding_backend is not None:
            if (not isinstance(embedding_backend, dict) or set(embedding_backend) != {"name", "revision"}
                    or any(not isinstance(embedding_backend[k], str) or not embedding_backend[k].strip()
                           for k in ("name", "revision"))):
                raise ValueError("explicit_embedding_backend_identity_required")

    @staticmethod
    def _case(value: str) -> str:
        if not isinstance(value, str) or not _CASE.fullmatch(value):
            raise ValueError("invalid_research_case_id")
        return value

    @staticmethod
    def _input(value, name: str) -> Path:
        path = Path(value).expanduser().resolve()
        if not path.is_file():
            raise ValueError(f"{name}_required")
        return path

    def _ready(self, operation: str) -> dict:
        if not self.voice.operation_ready(operation):
            raise RuntimeError(f"research_backend_not_ready:{operation}")
        health = self.voice.health()
        if not isinstance(health, dict) or not health.get("ok"):
            raise RuntimeError(f"research_backend_not_ready:{operation}")
        return health

    @staticmethod
    def _backend_context(health: dict) -> dict:
        return {
            "backend": str(health.get("backend") or "unknown"),
            "engine": str(health.get("engine") or "ZoeVoiceGen"),
            "revision": str(health.get("version") or health.get("bundled_module_version") or "unknown"),
        }

    def _persist(self, case_id: str, evidence: dict, report: dict) -> dict:
        evidence_bytes = _canonical(evidence)
        evidence_sha = hashlib.sha256(evidence_bytes).hexdigest()
        report = dict(report)
        report.update({
            "schema": REPORT_SCHEMA,
            "evidence_sha256": evidence_sha,
            "evidence_basis": "executed_configured_backend",
            "production_ready": False,
            "runtime_readiness_changed": False,
        })
        case_root = self.output_root / case_id
        evidence_path = case_root / "evidence.json"
        report_path = case_root / "report.json"
        _atomic_json(evidence_path, evidence)
        try:
            _atomic_json(report_path, report)
        except Exception:
            evidence_path.unlink(missing_ok=True)
            raise
        return {
            **report,
            "evidence_path": str(evidence_path),
            "report_path": str(report_path),
        }

    def run_isolation(self, case_id, mixture_audio, reference_audio, **settings) -> dict:
        case_id = self._case(case_id)
        mixture = self._input(mixture_audio, "mixture_audio")
        reference = self._input(reference_audio, "reference_audio")
        health = self._ready("voice_isolation")
        result = self.voice.isolate(mixture, **settings)
        if not isinstance(result, dict) or result.get("ok") is not True or not result.get("artifact_id"):
            raise RuntimeError("research_backend_failed:voice_isolation")
        estimate = self.voice.artifact_path(result["artifact_id"])
        if estimate is None:
            raise RuntimeError("research_output_missing:voice_isolation")
        metrics = isolation_from_wavs(reference, mixture, estimate)
        evidence = {
            "schema": EVIDENCE_SCHEMA,
            "case_id": case_id,
            "operation": "voice_isolation",
            "created_unix": time.time(),
            "backend": self._backend_context(health),
            "settings": settings,
            "inputs": {
                "reference_sha256": _sha256(reference),
                "mixture_sha256": _sha256(mixture),
            },
            "output": {
                "artifact_id": result["artifact_id"],
                "sha256": _sha256(estimate),
            },
        }
        return self._persist(case_id, evidence, {
            "status": "measured",
            "operation": "voice_isolation",
            "metrics": metrics,
        })

    def run_voice_conversion(self, case_id, source_audio, target_reference, **settings) -> dict:
        case_id = self._case(case_id)
        source = self._input(source_audio, "source_audio")
        target = self._input(target_reference, "target_reference")
        health = self._ready("voice_conversion")
        result = self.voice.convert(source, target_reference=target, **settings)
        if not isinstance(result, dict) or result.get("ok") is not True or not result.get("artifact_id"):
            raise RuntimeError("research_backend_failed:voice_conversion")
        converted = self.voice.artifact_path(result["artifact_id"])
        if converted is None:
            raise RuntimeError("research_output_missing:voice_conversion")

        if self.embedding_provider is None:
            identity = {"status": "not_run", "reason": "embedding_backend_not_configured"}
            status = "incomplete"
            embedding = None
        else:
            source_vector = self.embedding_provider(source)
            target_vector = self.embedding_provider(target)
            converted_vector = self.embedding_provider(converted)
            identity = {"status": "measured", **identity_metrics(source_vector, target_vector, converted_vector)}
            status = "measured"
            embedding = dict(self.embedding_backend)

        evidence = {
            "schema": EVIDENCE_SCHEMA,
            "case_id": case_id,
            "operation": "voice_conversion",
            "created_unix": time.time(),
            "backend": self._backend_context(health),
            "embedding_backend": embedding,
            "settings": settings,
            "inputs": {
                "source_sha256": _sha256(source),
                "target_reference_sha256": _sha256(target),
            },
            "output": {
                "artifact_id": result["artifact_id"],
                "sha256": _sha256(converted),
            },
            "identity_measurement": identity["status"],
        }
        return self._persist(case_id, evidence, {
            "status": status,
            "operation": "voice_conversion",
            "identity": identity,
        })

    def run_batch(self, manifest: dict) -> dict:
        """Run a validated batch and retain failures as first-class evidence."""
        if not isinstance(manifest, dict) or manifest.get("schema") != "zoevoicegen.research_batch.v1":
            raise ValueError("unsupported_research_batch_schema")
        if set(manifest) != {"schema", "cases"} or not isinstance(manifest["cases"], list) or not manifest["cases"]:
            raise ValueError("research_batch_cases_required")
        if len(manifest["cases"]) > 1000:
            raise ValueError("research_batch_too_large")

        allowed = {"voice_isolation", "voice_conversion"}
        seen = set()
        for case in manifest["cases"]:
            if not isinstance(case, dict):
                raise ValueError("research_batch_case_object_required")
            case_id = self._case(case.get("case_id"))
            operation = case.get("operation")
            if case_id in seen:
                raise ValueError("duplicate_research_case_id")
            if operation not in allowed:
                raise ValueError("unsupported_research_batch_operation")
            settings = case.get("settings", {})
            if not isinstance(settings, dict):
                raise ValueError("research_case_settings_object_required")
            seen.add(case_id)

        results = []
        for case in manifest["cases"]:
            case_id, operation = case["case_id"], case["operation"]
            settings = case.get("settings", {})
            try:
                if operation == "voice_isolation":
                    result = self.run_isolation(case_id, case.get("mixture_audio"),
                                                case.get("reference_audio"), **settings)
                else:
                    result = self.run_voice_conversion(case_id, case.get("source_audio"),
                                                       case.get("target_reference"), **settings)
                results.append({"case_id": case_id, **{
                    k: v for k, v in result.items()
                    if k not in {"evidence_path", "report_path", "schema",
                                 "evidence_sha256", "evidence_basis",
                                 "production_ready", "runtime_readiness_changed"}
                }})
            except Exception as exc:
                results.append({"case_id": case_id, "operation": operation,
                                "status": "failed",
                                "error": f"{exc.__class__.__name__}: {exc}"[:240]})

        counts = {"total": len(results), "measured": 0, "incomplete": 0, "failed": 0}
        isolation_values = []
        source_values, target_values = [], []
        for result in results:
            status = result["status"]
            if status in counts:
                counts[status] += 1
            if status == "measured" and result.get("operation") == "voice_isolation":
                value = (result.get("metrics") or {}).get("si_sdri_db")
                if type(value) in (int, float):
                    isolation_values.append(float(value))
            identity = result.get("identity") or {}
            if identity.get("status") == "measured":
                source_values.append(float(identity["source_cosine"]))
                target_values.append(float(identity["target_cosine"]))

        def mean(values):
            return sum(values) / len(values) if values else None

        summary = {
            "schema": "zoevoicegen.research_batch_report.v1",
            "status": ("failed" if counts["failed"] else
                       "incomplete" if counts["incomplete"] else "measured"),
            "counts": counts,
            "cases": results,
            "aggregate": {
                "isolation": {"measured_count": len(isolation_values),
                              "mean_si_sdri_db": mean(isolation_values)},
                "identity": {"measured_count": len(source_values),
                             "mean_source_cosine": mean(source_values),
                             "mean_target_cosine": mean(target_values)},
            },
            "production_ready": False,
            "runtime_readiness_changed": False,
        }
        batch_bytes = _canonical(manifest)
        summary["manifest_sha256"] = hashlib.sha256(batch_bytes).hexdigest()
        summary_path = self.output_root / "batch-summary.json"
        _atomic_json(summary_path, summary)
        return {**summary, "summary_path": str(summary_path)}
