"""Serializable, local-only ZoeOS integration for the existing tattoo pipeline."""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import replace
from pathlib import Path
import re
import tempfile
from threading import RLock
from typing import Any
import uuid

from skills.imagegen.tattoo_detailing import (
    apply_tattoo_detailing, build_tattoo_detail_plan, normalize_tattoo_targets,
    tattoo_detail_status,
)
from skills.imagegen.tattoo_similarity import tattoo_similarity_status, verify_tattoo_targets


SCHEMA = "zoeos.surfacecorrect.result.v1"
PERMISSIONS = frozenset({"files.read", "workspace.write", "models.use"})
MAX_IMAGE_PIXELS = 16_777_216
MAX_IMAGE_BYTES = 32 * 1024 * 1024


class SurfaceCorrectError(RuntimeError):
    """A rejected request or unsuccessful correction, safe to show to the owner."""


def chat_payload(message: str) -> dict:
    """Parse explicit JSON without guessing references, geometry, or permission."""
    raw = str(message or "").strip()
    raw = re.sub(r"^/skill\s+surfacecorrect\b\s*", "", raw, flags=re.I)
    raw = re.sub(r"^zoe\s*surface\s*correct\b\s*:?\s*", "", raw, flags=re.I)
    if raw.lower() in {"", "status", "help"}:
        return {"action": raw.lower() or "help"}
    if not raw.startswith("{"):
        return {"action": "help"}
    try:
        value = json.loads(raw)
    except ValueError:
        return {"_input_error": "ZoeSurfaceCorrect requires valid JSON after the skill name."}
    if not isinstance(value, dict):
        return {"_input_error": "ZoeSurfaceCorrect request must be an object."}
    return value


def _image(source: Any):
    from PIL import Image
    if not isinstance(source, str) or not source.strip() or "://" in source:
        raise SurfaceCorrectError("A local image file is required.")
    path = Path(source).expanduser().resolve()
    if not path.is_file() or path.stat().st_size > MAX_IMAGE_BYTES:
        raise SurfaceCorrectError("Image is missing or exceeds the 32 MiB input limit.")
    with path.open("rb") as stream:
        raw = stream.read(MAX_IMAGE_BYTES + 1)
    if len(raw) > MAX_IMAGE_BYTES:
        raise SurfaceCorrectError("Image exceeds the 32 MiB input limit.")
    from io import BytesIO
    with Image.open(BytesIO(raw)) as opened:
        if opened.width * opened.height > MAX_IMAGE_PIXELS:
            raise SurfaceCorrectError("Image exceeds the 16 megapixel input limit.")
        image = opened.convert("RGB")
    return image, hashlib.sha256(raw).hexdigest(), raw


class _InputSnapshots:
    """Capture each original once and keep execution paths out of public reports."""

    def __init__(self, root: Path):
        self.root = root.resolve()
        self._sources: dict[str, str] = {}
        self._captured: dict[str, tuple[Path, str]] = {}
        self._references: dict[str, str] = {}
        self._reference_paths: dict[str, str] = {}
        self._public_paths: dict[str, str] = {}

    def capture(self, source: Any):
        if not isinstance(source, str) or not source.strip() or "://" in source:
            raise SurfaceCorrectError("A local image file is required.")
        original = self._sources.get(source)
        if original is None:
            original = str(Path(source).expanduser().resolve())
            self._sources[source] = original
            self._sources.setdefault(original, original)
        if original in self._captured:
            path, digest = self._captured[original]
            return original, path, digest, None
        image, digest, raw = _image(original)
        path = self.root / f"captured-{len(self._captured):03d}.img"
        self._public_paths[str(path)] = original
        path.write_bytes(raw)
        path.chmod(0o400)
        self._captured[original] = path, digest
        return original, path, digest, image

    def reference(self, source: Any, *, canonical_sort: bool = False):
        original, _, digest, _ = self.capture(source)
        # The editor uses the source string as its final sorting key. Tattoo
        # sources were already canonicalized; conditioning sources were not.
        key = original if canonical_sort else source
        self._references[key] = original
        return key, original, digest

    def materialize_references(self):
        for index, (key, original) in enumerate(sorted(self._references.items())):
            path = self.root / f"reference-{index:03d}.img"
            self._public_paths[str(path)] = original
            # Aliases share the captured bytes, but receive ordered names so
            # replacing paths cannot reorder equally weighted adapters.
            path.hardlink_to(self._captured[original][0])
            self._reference_paths[key] = str(path)

    def reference_path(self, key: str) -> str:
        return self._reference_paths[key]

    def publish(self, value):
        if isinstance(value, str):
            return self._public_paths.get(value, value)
        if isinstance(value, list):
            return [self.publish(item) for item in value]
        if isinstance(value, dict):
            result = {key: self.publish(item) for key, item in value.items()
                      if key != "fingerprint_sha256"}
            if "fingerprint_sha256" in value:
                canonical = json.dumps(result, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
                result["fingerprint_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            return result
        return value

    def public_error(self, message: str) -> str:
        for private, original in sorted(self._public_paths.items(), key=lambda item: -len(item[0])):
            message = message.replace(private, original)
        return message.replace(str(self.root), "[private image snapshot]")


def _request(payload: dict, snapshots: _InputSnapshots) -> tuple[Any, dict, dict, dict]:
    _, _, source_hash, image = snapshots.capture(payload.get("source_image"))
    targets = payload.get("tattoo_targets")
    if not isinstance(targets, list) or not 1 <= len(targets) <= 8 or not all(isinstance(t, dict) for t in targets):
        raise SurfaceCorrectError("Supply one to eight tattoo targets with reference_source and bbox.")
    identifiers = set()
    reference_hashes = []
    execution_targets = []
    for index, target in enumerate(targets):
        bbox = target.get("bbox")
        if not isinstance(bbox, list) or len(bbox) != 4 or any(type(v) is not int for v in bbox):
            raise SurfaceCorrectError("Tattoo bbox must be four integer pixels: [left, top, right, bottom].")
        left, top, right, bottom = bbox
        if not (0 <= left < right <= image.width and 0 <= top < bottom <= image.height):
            raise SurfaceCorrectError("Tattoo bbox must be entirely within the source image.")
        identifier = str(target.get("target_id", f"tattoo-{index:03d}"))
        if not identifier or identifier in identifiers:
            raise SurfaceCorrectError("Tattoo target IDs must be nonempty and unique.")
        identifiers.add(identifier)
        for field in ("feather_radius", "dilate_radius"):
            radius = float(target.get(field, 4 if field == "feather_radius" else 3))
            if not math.isfinite(radius) or not 0 <= radius <= 32:
                raise SurfaceCorrectError(f"{field} must be between 0 and 32 pixels.")
        key, original, digest = snapshots.reference(target.get("reference_source"), canonical_sort=True)
        reference_hashes.append({"target_id": identifier, "source": original, "sha256": digest})
        execution_targets.append(dict(target, reference_source=key))
    retries = payload.get("tattoo_similarity_retries", 2)
    if type(retries) is not int or not 0 <= retries <= 6:
        raise SurfaceCorrectError("tattoo_similarity_retries must be an integer between 0 and 6.")
    seed = payload.get("seed")
    if seed is not None and (type(seed) is not int or not 0 <= seed <= 2**32 - 4000):
        raise SurfaceCorrectError("seed must be a nonnegative integer below 2**32 - 4000.")
    conditioning = {}
    provenance = {"source_sha256": source_hash, "reference_sha256": reference_hashes}
    for key, hash_key in (("identity_references", "identity_reference_sha256"),
                          ("style_references", "style_reference_sha256")):
        refs = payload.get(key, [])
        if not isinstance(refs, list) or len(refs) > 8 or not all(isinstance(ref, dict) for ref in refs):
            raise SurfaceCorrectError(f"{key} must be an array of at most eight reference objects.")
        conditioning[key] = []
        provenance[hash_key] = []
        for index, reference in enumerate(refs):
            source_key, original, digest = snapshots.reference(reference.get("source"))
            conditioning[key].append(dict(reference, source=source_key))
            provenance[hash_key].append({"index": index, "source": original, "sha256": digest})
    snapshots.materialize_references()
    for target in execution_targets:
        target["reference_source"] = snapshots.reference_path(target["reference_source"])
    for refs in conditioning.values():
        for reference in refs:
            reference["source"] = snapshots.reference_path(reference["source"])
    plan = build_tattoo_detail_plan(
        normalize_tattoo_targets(execution_targets), str(payload.get("prompt", "")),
        similarity_threshold=payload.get("tattoo_similarity_threshold", 0.84),
        max_similarity_retries=retries,
    )
    return image, plan, provenance, conditioning


def _checked_editor(prompt: str, **kwargs) -> dict:
    from skills.imagegen.v1_editor import V1EditorConfig, inpaint_with_references
    # This host skill has no network permission, even if standalone ImageGen does.
    config = replace(V1EditorConfig.from_env(), local_files_only=True)
    result = inpaint_with_references(prompt, **(kwargs | {"config": config}))
    if not isinstance(result, dict) or result.get("ok") is not True:
        raise SurfaceCorrectError("The tattoo backend did not complete successfully.")
    return result


class SurfaceCorrectRunner:
    def __init__(self, runtime_root: str | Path | None = None):
        self.runtime_root = Path(runtime_root or Path(__file__).resolve().parents[2] / ".zoeos_runtime" / "surfacecorrect")
        self._lock = RLock()

    def health(self) -> dict:
        verifier = tattoo_similarity_status()
        correction = tattoo_detail_status()
        return {
            "ok": True, "skill_id": "surfacecorrect", "project_version": "0.1.1",
            "verification": verifier, "correction": correction,
            "offline_enforced": True,
            "full_cylindrical_unwrap": False, "mirroring": False,
            "message": "ZoeSurfaceCorrect is connected. " + (
                "Local tattoo correction is configured; quality still requires validation with real outputs."
                if correction.get("ready") else
                "Tattoo correction needs local ImageGen model weights and adapters. Verification can run separately when Pillow is available."
            ),
        }

    def artifact_path(self, artifact_id: str, kind: str = "image") -> Path | None:
        if not re.fullmatch(r"surface_[0-9a-f]{32}", str(artifact_id)) or kind not in {"image", "report"}:
            return None
        path = self.runtime_root / (artifact_id + (".png" if kind == "image" else ".json"))
        return path if path.is_file() else None

    def _save(self, result: dict, image=None) -> dict:
        self.runtime_root.mkdir(parents=True, exist_ok=True)
        artifact_id = "surface_" + uuid.uuid4().hex
        png = self.runtime_root / (artifact_id + ".png")
        report = self.runtime_root / (artifact_id + ".json")
        result = dict(result, artifact_id=artifact_id,
                      report_url=f"/api/surfacecorrect/artifact?artifact_id={artifact_id}&kind=report")
        try:
            if image is not None:
                image.save(png, format="PNG")
                result["image_url"] = f"/api/surfacecorrect/artifact?artifact_id={artifact_id}&kind=image"
                result["output_sha256"] = hashlib.sha256(png.read_bytes()).hexdigest()
            report.write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
        except Exception:
            png.unlink(missing_ok=True)
            report.unlink(missing_ok=True)
            raise
        return result

    def execute(self, payload: dict | None = None) -> dict:
        """Raise on failure so the existing execution controller emits a failed receipt."""
        with self._lock:
            try:
                return self._execute(payload or {})
            except SurfaceCorrectError:
                raise
            except Exception as exc:
                raise SurfaceCorrectError(f"ZoeSurfaceCorrect failed: {exc}") from exc

    def _execute(self, payload: dict) -> dict:
        if not isinstance(payload, dict):
            raise SurfaceCorrectError("ZoeSurfaceCorrect request must be an object.")
        if payload.get("_input_error"):
            raise SurfaceCorrectError(str(payload["_input_error"]))
        action = str(payload.get("action", "plan")).lower()
        if action == "status":
            return self.health()
        if action == "help":
            return {"ok": True, "action": "help", "message": (
                "ZoeSurfaceCorrect is connected. Supply a source image, a cropped tattoo reference, "
                "and its [left, top, right, bottom] region. Use /skill surfacecorrect followed by a JSON "
                "request with action plan, verify, or correct. Correction also requires execute: true."
            )}
        if action not in {"plan", "verify", "correct"}:
            raise SurfaceCorrectError("Supported actions are status, help, plan, verify, and correct.")
        if action == "correct" and payload.get("execute") is not True:
            raise SurfaceCorrectError("Correction requires execute: true; use action: plan to preview.")
        snapshots = None
        try:
            with tempfile.TemporaryDirectory(prefix="zoe-surfacecorrect-") as temporary:
                snapshots = _InputSnapshots(Path(temporary))
                return self._execute_images(payload, action, snapshots)
        except Exception as exc:
            message = snapshots.public_error(str(exc)) if snapshots is not None else str(exc)
            if not isinstance(exc, SurfaceCorrectError):
                message = "ZoeSurfaceCorrect failed: " + message
            raise SurfaceCorrectError(message) from None

    def _execute_images(self, payload: dict, action: str, snapshots: _InputSnapshots) -> dict:
        image, plan, provenance, conditioning = _request(payload, snapshots)
        result = {"ok": True, "schema": SCHEMA, "project": "ZoeSurfaceCorrect", "project_version": "0.1.1",
                  "action": action, "provenance": provenance, "mirroring": False, "full_cylindrical_unwrap": False}
        if action == "plan":
            return snapshots.publish(result | {"plan": plan, "message": "ZoeSurfaceCorrect prepared the tattoo correction plan. No image was changed."})
        threshold = plan["verification"]["threshold"]
        if action == "verify":
            verification = verify_tattoo_targets(image, plan["targets"], threshold=threshold)
            passed = verification["all_verified"] is True
            result.update(verification=verification, verified=passed, message=(
                "Tattoo verification finished: all regions meet the structural-similarity threshold. This is not proof of an exact match."
                if passed else "Tattoo verification finished: one or more regions are below the similarity threshold. The source image is unchanged."
            ))
            return self._save(snapshots.publish(result))
        status = tattoo_detail_status()
        if not status.get("ready"):
            raise SurfaceCorrectError("Tattoo correction is unavailable: " + "; ".join(status.get("blockers", [])))
        detailed = apply_tattoo_detailing(
            image, plan["targets"], original_prompt=str(payload.get("prompt", "")),
            negative_prompt=payload.get("negative_prompt"), seed=payload.get("seed"),
            identity_references=conditioning["identity_references"],
            style_references=conditioning["style_references"],
            editor_fn=_checked_editor,
            similarity_threshold=threshold, max_similarity_retries=plan["verification"]["max_retries"],
        )
        if detailed.get("ok") is not True:
            raise SurfaceCorrectError("The tattoo backend did not complete successfully.")
        candidate = detailed.get("image")
        if candidate is None or candidate.size != image.size:
            raise SurfaceCorrectError("The tattoo backend returned no image or changed its dimensions.")
        # Only explicit regions may change, regardless of the model's full-frame output.
        candidate = candidate.convert("RGB")
        protected = image.copy()
        for target in plan["targets"]:
            box = tuple(target["bbox"])
            protected.paste(candidate.crop(box), box)
        verification = verify_tattoo_targets(protected, plan["targets"], threshold=threshold)
        if verification.get("all_verified") is not True:
            raise SurfaceCorrectError("Correction did not meet the final tattoo-similarity threshold. No corrected image was published.")
        result.update(
            verified=True, verification=verification,
            tattoo_detail={key: value for key, value in detailed.items() if key != "image"},
            outside_target_pixels_preserved=True,
            message="ZoeSurfaceCorrect saved the corrected image and report. All marked regions meet the structural-similarity threshold; exact matching is not guaranteed.",
        )
        return self._save(snapshots.publish(result), protected)


def main(payload: dict | None = None) -> dict:
    """Public skill entrypoint; the host binds execute() to preserve failure receipts."""
    try:
        return SurfaceCorrectRunner().execute(payload)
    except SurfaceCorrectError as exc:
        return {"ok": False, "schema": SCHEMA, "blocker": str(exc)}
