from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shutil
import sys
import threading
import traceback
import uuid
from dataclasses import asdict, dataclass, is_dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[2]
SKILL_ROOT = Path(__file__).resolve().parent
DEFAULT_JOB_ROOT = SKILL_ROOT / "jobs"
DEFAULT_ENGINE_ROOT = SKILL_ROOT / "engine"
DEFAULT_RUNTIME_ROOT = PROJECT_ROOT / "runtime" / "zoeforge"
JOB_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,63}$")
REQUIRED_ROLES = ("front", "three_quarter", "side", "back")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _inside(path: Path, root: Path) -> bool:
    return path == root or root in path.parents


def _json_object(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"json_object_required:{path.name}")
    return value


@dataclass(frozen=True)
class ZoeForgeJob:
    job_id: str
    root: Path
    views_root: Path
    view_manifest_path: Path
    fusion_manifest_path: Path
    character_name: str
    views: dict[str, Path]

    @classmethod
    def load(cls, job_id: str, job_root: Path = DEFAULT_JOB_ROOT) -> "ZoeForgeJob":
        if not JOB_ID_RE.fullmatch(job_id):
            raise ValueError("invalid_job_id")

        jobs = Path(job_root).resolve()
        root = (jobs / job_id).resolve()
        if not _inside(root, jobs) or not root.is_dir():
            raise ValueError("job_not_found")

        views_root = (root / "views").resolve()
        view_manifest_path = views_root / "views_manifest.json"
        fusion_manifest_path = views_root / "fusion_manifest.json"
        if not view_manifest_path.is_file() or not fusion_manifest_path.is_file():
            raise ValueError("job_manifests_missing")

        view_manifest = _json_object(view_manifest_path)
        fusion_manifest = _json_object(fusion_manifest_path)
        if view_manifest.get("schema") != "zoeforge.multiview.v1":
            raise ValueError("unsupported_view_manifest")
        if view_manifest.get("single_subject") is not True:
            raise ValueError("single_subject_required")
        if view_manifest.get("fusion_policy") != "STRICT_ONE_CHARACTER":
            raise ValueError("strict_fusion_policy_required")
        if fusion_manifest.get("subject_count") != 1 or fusion_manifest.get("strict_one_character") is not True:
            raise ValueError("strict_one_character_required")

        declared: dict[str, Path] = {}
        for item in view_manifest.get("views", []):
            role = str(item.get("role", ""))
            relative = Path(str(item.get("file", "")))
            if role not in REQUIRED_ROLES or relative.is_absolute() or ".." in relative.parts:
                raise ValueError(f"invalid_view:{role or 'unknown'}")
            resolved = (views_root / relative).resolve()
            if not _inside(resolved, views_root) or not resolved.is_file():
                raise ValueError(f"view_missing:{role}")
            if resolved.stat().st_size < 1024:
                raise ValueError(f"view_too_small:{role}")
            declared[role] = resolved

        missing = [role for role in REQUIRED_ROLES if role not in declared]
        if missing:
            raise ValueError("missing_views:" + ",".join(missing))

        fused: dict[str, Path] = {}
        for item in fusion_manifest.get("views", []):
            role = str(item.get("role", ""))
            relative = Path(str(item.get("image", "")))
            if role not in REQUIRED_ROLES or relative.is_absolute() or ".." in relative.parts:
                raise ValueError(f"invalid_fusion_view:{role or 'unknown'}")
            resolved = (views_root / relative).resolve()
            if not _inside(resolved, views_root) or not resolved.is_file():
                raise ValueError(f"fusion_view_missing:{role}")
            fused[role] = resolved

        if set(fused) != set(REQUIRED_ROLES):
            raise ValueError("fusion_roles_incomplete")
        for role in REQUIRED_ROLES:
            if fused[role] != declared[role]:
                raise ValueError(f"manifest_view_mismatch:{role}")

        return cls(
            job_id=job_id,
            root=root,
            views_root=views_root,
            view_manifest_path=view_manifest_path,
            fusion_manifest_path=fusion_manifest_path,
            character_name=str(view_manifest.get("character_name") or "Zoe"),
            views=declared,
        )

    def write_resolved_fusion(self, destination: Path) -> Path:
        manifest = _json_object(self.fusion_manifest_path)
        for item in manifest["views"]:
            role = item["role"]
            item["image"] = str(self.views[role])
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        return destination

    def summary(self) -> dict:
        return {
            "job_id": self.job_id,
            "character_name": self.character_name,
            "roles": list(REQUIRED_ROLES),
            "strict_one_character": True,
            "source": str(self.root.relative_to(PROJECT_ROOT)),
        }


class ZoeForgeRunner:
    """Validated asynchronous bridge from ZoeOS to the ZoeForge v1.1 engine."""

    REQUIRED_ENGINE_FILES = (
        "live_generation_backend.py",
        "run_hunyuan3d_2mv.py",
        "mesh_cleanup.py",
        "validator.py",
        "material_verifier.py",
        "usdz_compatibility.py",
        "usd_exporter.py",
    )

    def __init__(
        self,
        *,
        job_root: Path | str = DEFAULT_JOB_ROOT,
        runtime_root: Path | str = DEFAULT_RUNTIME_ROOT,
        engine_root: Path | str | None = None,
    ):
        self.job_root = Path(job_root).resolve()
        self.runtime_root = Path(runtime_root).resolve()
        configured = engine_root or os.environ.get("ZOEFORGE_ENGINE_ROOT") or DEFAULT_ENGINE_ROOT
        self.engine_root = Path(configured).resolve()
        self._lock = threading.RLock()
        self._threads: dict[str, threading.Thread] = {}

    def _load_engine_module(self, name: str):
        path = self.engine_root / f"{name}.py"
        if not path.is_file():
            raise RuntimeError(f"engine_module_missing:{name}")
        root = str(self.engine_root)
        if root not in sys.path:
            sys.path.insert(0, root)
        module_name = f"_zoeforge_engine_{name}"
        spec = importlib.util.spec_from_file_location(module_name, path)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"engine_module_unloadable:{name}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        spec.loader.exec_module(module)
        return module

    def preflight(self, job_id: str = "zoe-nautical-v1") -> dict:
        report: dict[str, Any] = {
            "ok": False,
            "skill": "ZoeForge",
            "engine_version": "1.1",
            "job_id": job_id,
            "timestamp": _now(),
        }
        try:
            job = ZoeForgeJob.load(job_id, self.job_root)
            report["job"] = {"ok": True, **job.summary()}
        except Exception as exc:
            report["job"] = {"ok": False, "error": str(exc)}

        missing = [name for name in self.REQUIRED_ENGINE_FILES if not (self.engine_root / name).is_file()]
        report["engine"] = {
            "ok": not missing,
            "root": str(self.engine_root),
            "missing": missing,
        }
        if missing:
            report["message"] = "The bundled ZoeForge engine is incomplete."
            return report

        try:
            module = self._load_engine_module("live_generation_backend")
            backend = module.LiveHunyuanRunner().preflight()
        except Exception as exc:
            backend = {"ok": False, "mode": "error", "message": str(exc)}
        report["backend"] = backend
        report["ok"] = bool(report["job"]["ok"] and report["engine"]["ok"] and backend.get("ok"))
        if report["ok"]:
            report["message"] = "ZoeForge is ready to generate."
        elif not backend.get("ok"):
            report["message"] = backend.get("message") or "Configure a CUDA Hunyuan3D repository or ZoeForge GPU worker."
        return report

    def submit(self, job_id: str = "zoe-nautical-v1") -> dict:
        with self._lock:
            existing = self.status(job_id)
            if existing.get("state") in {"queued", "running"}:
                return existing
            preflight = self.preflight(job_id)
            if not preflight.get("ok"):
                return {"ok": False, "error": "zoeforge_not_ready", "preflight": preflight}

            run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
            initial = {
                "ok": True,
                "job_id": job_id,
                "run_id": run_id,
                "state": "queued",
                "phase": "preflight_complete",
                "submitted_at": _now(),
                "updated_at": _now(),
            }
            self._write_status(job_id, initial)
            thread = threading.Thread(target=self._execute, args=(job_id, run_id), daemon=True)
            self._threads[job_id] = thread
            thread.start()
            return initial

    def run_sync(self, job_id: str = "zoe-nautical-v1") -> dict:
        preflight = self.preflight(job_id)
        if not preflight.get("ok"):
            return {"ok": False, "error": "zoeforge_not_ready", "preflight": preflight}
        run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
        self._write_status(job_id, {
            "ok": True,
            "job_id": job_id,
            "run_id": run_id,
            "state": "queued",
            "phase": "preflight_complete",
            "submitted_at": _now(),
            "updated_at": _now(),
        })
        self._execute(job_id, run_id)
        return self.status(job_id)

    def status(self, job_id: str = "zoe-nautical-v1") -> dict:
        if not JOB_ID_RE.fullmatch(job_id):
            return {"ok": False, "error": "invalid_job_id"}
        path = self.runtime_root / job_id / "latest.json"
        if not path.is_file():
            return {"ok": True, "job_id": job_id, "state": "idle", "phase": "not_started"}
        try:
            return _json_object(path)
        except Exception as exc:
            return {"ok": False, "job_id": job_id, "state": "unknown", "error": str(exc)}

    def _write_status(self, job_id: str, payload: dict) -> None:
        root = self.runtime_root / job_id
        root.mkdir(parents=True, exist_ok=True)
        destination = root / "latest.json"
        temporary = root / "latest.json.tmp"
        temporary.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        temporary.replace(destination)

    @staticmethod
    def _plain(value: Any) -> Any:
        if is_dataclass(value):
            return asdict(value)
        if hasattr(value, "__dict__"):
            return dict(value.__dict__)
        return value

    @staticmethod
    def _artifact(path: Path) -> str:
        resolved = path.resolve()
        try:
            return str(resolved.relative_to(PROJECT_ROOT))
        except ValueError:
            return str(resolved)

    def _execute(self, job_id: str, run_id: str) -> None:
        run_root = self.runtime_root / job_id / run_id
        generated = run_root / "generated"
        reports = run_root / "reports"
        generated.mkdir(parents=True, exist_ok=True)
        reports.mkdir(parents=True, exist_ok=True)
        started = {
            "ok": True,
            "job_id": job_id,
            "run_id": run_id,
            "state": "running",
            "phase": "generation",
            "started_at": _now(),
            "updated_at": _now(),
        }
        self._write_status(job_id, started)

        try:
            job = ZoeForgeJob.load(job_id, self.job_root)
            fusion = job.write_resolved_fusion(reports / "resolved_fusion_manifest.json")
            backend_module = self._load_engine_module("live_generation_backend")
            live = backend_module.LiveHunyuanRunner().generate(fusion, generated)
            live_data = self._plain(live)
            if not live_data.get("ok") or not live_data.get("model_path"):
                raise RuntimeError("generation_failed:" + str(live_data.get("message") or live_data))

            raw_glb = Path(live_data["model_path"]).resolve()
            if not raw_glb.is_file() or raw_glb.stat().st_size < 4096:
                raise RuntimeError("generated_glb_missing_or_invalid")

            self._write_status(job_id, {**started, "phase": "validation", "updated_at": _now()})
            cleaned_glb = generated / "zoe_clean.glb"
            cleanup = self._load_engine_module("mesh_cleanup").clean_glb(
                raw_glb, cleaned_glb, reports / "cleanup_report.json"
            )
            final_glb = cleaned_glb if cleanup.get("ok") else raw_glb
            validation = self._load_engine_module("validator").validate_glb(
                final_glb, reports / "validation_report.json"
            )
            materials = self._load_engine_module("material_verifier").inspect_materials(
                final_glb, reports / "material_report.json"
            )
            compatibility = self._load_engine_module("usdz_compatibility").build_usdz_compatibility_report(
                final_glb, reports / "usdz_compatibility_report.json"
            )

            usdz_path = generated / "zoe.usdz"
            usdz_ok = False
            usdz_message = "USDZ export skipped because compatibility validation did not pass."
            if validation.get("ok") and compatibility.get("ok"):
                usdz_ok, usdz_message = self._load_engine_module("usd_exporter").export_usdz(
                    final_glb, usdz_path
                )

            result = {
                "ok": bool(validation.get("ok")),
                "job_id": job_id,
                "run_id": run_id,
                "state": "completed" if validation.get("ok") else "failed",
                "phase": "complete" if validation.get("ok") else "validation_failed",
                "updated_at": _now(),
                "backend": live_data,
                "cleanup": cleanup,
                "validation": validation,
                "materials": materials,
                "usdz_compatibility": compatibility,
                "artifacts": {
                    "glb": self._artifact(final_glb),
                    "usdz": self._artifact(usdz_path) if usdz_ok else None,
                    "reports": self._artifact(reports),
                },
                "usdz_export": {"ok": usdz_ok, "message": usdz_message},
            }
            (run_root / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
            self._write_status(job_id, result)
        except Exception as exc:
            failed = {
                "ok": False,
                "job_id": job_id,
                "run_id": run_id,
                "state": "failed",
                "phase": "error",
                "error": str(exc),
                "traceback": traceback.format_exc(limit=8),
                "updated_at": _now(),
            }
            run_root.mkdir(parents=True, exist_ok=True)
            (run_root / "result.json").write_text(json.dumps(failed, indent=2) + "\n", encoding="utf-8")
            self._write_status(job_id, failed)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the ZoeForge v1.1 ZoeOS bridge")
    sub = parser.add_subparsers(dest="command", required=True)
    health = sub.add_parser("health")
    health.add_argument("--job", default="zoe-nautical-v1")
    generate = sub.add_parser("generate")
    generate.add_argument("--job", default="zoe-nautical-v1")
    status = sub.add_parser("status")
    status.add_argument("--job", default="zoe-nautical-v1")
    args = parser.parse_args(argv)

    runner = ZoeForgeRunner()
    if args.command == "health":
        result = runner.preflight(args.job)
    elif args.command == "generate":
        result = runner.run_sync(args.job)
    else:
        result = runner.status(args.job)
    print(json.dumps(result, indent=2))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
