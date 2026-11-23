"""Durable training jobs and profile-scoped conversion, without global env changes."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time
import uuid
import wave

from .jaw_envelope import jaw_envelope
from .mfa_adapter import run_mfa_alignment
from .alignment_diagnostics import alignment_diagnostics
from .mouth_intent import build_mouth_intents
from .dynamics import restore_source_dynamics
from .active_voice import selection_status, verified_checkpoint
from .store import Store, atomic_json, digest, identifier, resolve_engine, cleanup_prepared
from .lifecycle import launch_worker, release_worker, wait_for_worker_release
from .provenance import build_conversion_record, verify_record

ACTIVE = {"queued", "preparing", "extracting", "training", "validating"}


class Studio:
    def __init__(self, module_root: Path, runtime_root: Path, voice_runner):
        self.module_root = Path(module_root)
        self.store = Store(Path(runtime_root) / "studio")
        self.runner = voice_runner
        self.store.importer = self.import_profile
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="zoevoicegen-training")
        self.processes: dict[str, subprocess.Popen] = {}
        self._doctor = None
        self._doctor_at = 0.0
        self.closed = False
        # Interrupted jobs never become successful solely because a file exists.
        for job in self.jobs():
            wait_for_worker_release(self.workdir(job["id"]))
            cleanup_prepared(self.workdir(job["id"]))
            if job["state"] in ACTIVE:
                job.update(state="interrupted", error="server_restarted_before_completion")
                self.save_job(job)

    def workdir(self, job_id: str) -> Path:
        return self.store.root / "jobs" / identifier(job_id)

    def job(self, job_id: str) -> dict:
        try:
            return json.loads((self.workdir(job_id) / "job.json").read_text())
        except FileNotFoundError:
            raise ValueError("job_not_found") from None

    def jobs(self) -> list[dict]:
        return sorted((json.loads(p.read_text()) for p in (self.store.root / "jobs").glob("*/job.json")),
                      key=lambda job: (job.get("created_at", job.get("updated_at", 0)), job["id"]))

    def save_job(self, job: dict) -> None:
        job["updated_at"] = time.time()
        atomic_json(self.workdir(job["id"]) / "job.json", job)

    def busy(self, profile_id: str) -> bool:
        return any(j["profile_id"] == profile_id and j["state"] in ACTIVE for j in self.jobs())

    def doctor(self) -> dict:
        if self._doctor is not None and time.monotonic() - self._doctor_at < 30:
            return self._doctor
        try:
            engine = resolve_engine(self.module_root, self.store.root)
            result = subprocess.run([sys.executable, str(Path(__file__).with_name("worker.py")),
                                     "--engine", str(engine), "--doctor"],
                                    capture_output=True, text=True, timeout=45, check=False)
            report = json.loads(result.stdout.strip())
            if result.returncode or not isinstance(report, dict):
                raise ValueError("worker_dependency_probe_failed")
        except Exception as exc:
            report = {"ready": False, "blockers": [str(exc)[:160]], "quality_tier": "engineering",
                      "hq_training_ready": False, "tts_training_ready": False}
        self._doctor, self._doctor_at = report, time.monotonic()
        return report

    def voice_health(self) -> dict:
        report = self.runner.health()
        status = selection_status(self.store, self.workdir, self.doctor)
        if status["selection_state"] == "default":
            return report
        operations = report.setdefault("operations", {})
        operations["voice_conversion"] = status
        native_ready = operations.get("native_tts", {}).get("ready") is True
        operations["selected_profile_tts"] = {
            "ready": bool(status["ready"] and native_ready),
            "profile_id": status["profile_id"], "checkpoint_id": status["checkpoint_id"],
            "quality_tier": "engineering", "human_reviewed": False,
            "blockers": status["blockers"] + ([] if native_ready else ["native_tts_not_ready"]),
        }
        report["ok"] = bool(report.get("ok") or status["ready"])
        report["active_conversion_profile"] = status["profile_id"]
        return report

    def preflight(self, profile_id: str, epochs: int = 20, batch_size: int = 2) -> dict:
        profile = self.store.load(profile_id)
        blockers = list(self.doctor()["blockers"])
        if type(epochs) is not int or not 1 <= epochs <= 200:
            blockers.append("epochs_must_be_1_to_200")
        if type(batch_size) is not int or not 1 <= batch_size <= 4:
            blockers.append("batch_size_must_be_1_to_4")
        if len(profile["samples"]) < 2:
            blockers.append("two_separate_recordings_required")
        if not profile.get("authorisation", {}).get("attested"):
            blockers.append("voice_authorisation_required")
        if self.busy(profile_id):
            blockers.append("profile_training_already_active")
        seconds = sum(s["seconds"] for s in profile["samples"])
        warnings = ["Engineering VC uses MFCC, pYIN and Griffin-Lim. It is not the production voice-quality model.",
                    "Training cleanup removes noise, not music or overlapping voices. Supply one isolated authorised voice."]
        if seconds < 600:
            warnings.append("Less than 10 minutes of recordings: use this dataset for pipeline testing, not a final quality claim.")
        return {"ready": not blockers, "blockers": blockers, "warnings": warnings,
                "recordings": len(profile["samples"]), "seconds": seconds, "quality_tier": "engineering"}

    def start(self, profile_id: str, epochs: int, batch_size: int, *, confirmed: bool,
              clean_voice_confirmed: bool, resume_job_id: str | None = None) -> dict:
        if confirmed is not True or clean_voice_confirmed is not True:
            raise ValueError("confirm_local_training_and_single_isolated_voice")
        with self.store.lock:
            if self.closed:
                raise ValueError("studio_is_closing")
            report = self.preflight(profile_id, epochs, batch_size)
            if not report["ready"]:
                raise ValueError("training_blocked:" + ",".join(report["blockers"]))
            if sum(j["state"] in ACTIVE for j in self.jobs()) >= 4:
                raise ValueError("training_queue_full")
            profile = self.store.load(profile_id)
            samples = [{"id": s["id"], "sha256": s["sha256"],
                        "path": str(self.store.sample_path(profile_id, s["id"]))} for s in profile["samples"]]
            dataset_hash = hashlib.sha256(json.dumps([(s["id"], s["sha256"]) for s in samples]).encode()).hexdigest()
            spec = {"profile_id": profile_id, "samples": samples, "epochs": epochs, "batch_size": batch_size,
                    "dataset_sha256": dataset_hash, "quality_tier": "engineering"}
            if resume_job_id:
                prior = self.job(resume_job_id)
                checkpoint = self.workdir(resume_job_id) / "checkpoint.pt"
                if prior["profile_id"] != profile_id or prior["state"] in ACTIVE or prior["dataset_sha256"] != dataset_hash:
                    raise ValueError("resume_requires_same_profile_and_unchanged_dataset")
                if not checkpoint.is_file() or not prior.get("checkpoint_sha256") or digest(checkpoint) != prior["checkpoint_sha256"]:
                    raise ValueError("no_verified_resume_checkpoint")
                if epochs <= int(prior.get("epoch", 0)):
                    raise ValueError("resume_total_epochs_must_increase")
                spec.update(resume_checkpoint=str(checkpoint), resume_sha256=digest(checkpoint))
            job_id = uuid.uuid4().hex
            atomic_json(self.workdir(job_id) / "spec.json", spec)
            job = {"id": job_id, "profile_id": profile_id, "state": "queued", "created_at": time.time(),
                   "dataset_sha256": dataset_hash, "epoch": 0, "total_epochs": epochs,
                   "quality_tier": "engineering", "resume_job_id": resume_job_id}
            self.save_job(job)
            self.pool.submit(self._run, job_id)
            return job

    def _terminate(self, process: subprocess.Popen) -> None:
        if process.poll() is not None:
            return
        try:
            if os.name == "posix":
                os.killpg(process.pid, signal.SIGTERM)
            else:
                process.terminate()
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            if os.name == "posix":
                os.killpg(process.pid, signal.SIGKILL)
            else:
                process.kill()
            process.wait(timeout=5)
        except ProcessLookupError:
            pass

    def _run(self, job_id: str) -> None:
        process = None
        timer = None
        try:
            with self.store.lock:
                job = self.job(job_id)
                if job["state"] != "queued":
                    return
                job["state"] = "preparing"
                self.save_job(job)
                engine = resolve_engine(self.module_root, self.store.root)
                work = self.workdir(job_id)
                process = launch_worker(
                    [sys.executable, "-u", str(Path(__file__).with_name("worker.py")),
                     "--engine", str(engine), "--spec", str(work / "spec.json"), "--work", str(work)],
                    work, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                )
                self.processes[job_id] = process
            timer = threading.Timer(6 * 3600, lambda: self._terminate(process))
            timer.daemon = True
            timer.start()
            for line in process.stdout:
                if not line.startswith("ZVG_EVENT ") or len(line) > 64000:
                    continue
                event = json.loads(line[len("ZVG_EVENT "):])
                with self.store.lock:
                    job = self.job(job_id)
                    if job["state"] == "cancelled":
                        break
                    phase = event.get("phase")
                    # Completion is promoted only after successful process exit and artifact checks.
                    if phase in ACTIVE:
                        job["state"] = phase
                    for key in ("epoch", "total_epochs", "loss", "recording", "recordings", "checkpoint_sha256"):
                        if key in event:
                            job[key] = event[key]
                    if phase == "failed":
                        job["error"] = event.get("detail") or event.get("error")
                    self.save_job(job)
            code = process.wait()
            with self.store.lock:
                job = self.job(job_id)
                if job["state"] == "cancelled":
                    return
                if code != 0:
                    raise ValueError(job.get("error") or "training_worker_failed")
                result = json.loads((work / "result.json").read_text())
                if digest(work / "checkpoint.pt") != result["checkpoint_sha256"] or digest(work / "preview.wav") != result["preview_sha256"]:
                    raise ValueError("training_output_integrity_failed")
                checkpoint = {"id": job_id, "sha256": result["checkpoint_sha256"], "epoch": result["epoch"],
                              "quality_tier": "engineering", "human_reviewed": False,
                              "validation_mel_l1": result["validation_mel_l1"], "backend_config": result["backend_config"]}
                profile = self.store.load(job["profile_id"])
                profile["checkpoints"].append(checkpoint)
                profile["selected_checkpoint"] = profile["selected_checkpoint"] or job_id
                profile["state"] = "trained_unreviewed"
                self.store.save(profile)
                job.update(state="completed", result=result, checkpoint_sha256=result["checkpoint_sha256"], epoch=result["epoch"])
                self.save_job(job)
        except Exception as exc:
            with self.store.lock:
                job = self.job(job_id)
                if job["state"] != "cancelled":
                    job.update(state="failed", error=str(exc)[:240])
                    self.save_job(job)
        finally:
            if timer:
                timer.cancel()
            if process and process.poll() is None:
                self._terminate(process)
            if process:
                release_worker(process)
            with self.store.lock:
                cleanup_prepared(self.workdir(job_id))
                self.processes.pop(job_id, None)

    def cancel(self, job_id: str) -> dict:
        with self.store.lock:
            job = self.job(job_id)
            if job["state"] not in ACTIVE:
                return job
            job["state"] = "cancelled"
            self.save_job(job)
            process = self.processes.get(job_id)
        if process:
            self._terminate(process)
        with self.store.lock:
            cleanup_prepared(self.workdir(job_id))
        return self.job(job_id)

    def select_checkpoint(self, profile_id: str, checkpoint_id: str) -> dict:
        with self.store.lock:
            profile = self.store.load(profile_id)
            if not any(c["id"] == checkpoint_id for c in profile["checkpoints"]):
                raise ValueError("checkpoint_not_in_profile")
            profile["selected_checkpoint"] = checkpoint_id
            self.store.save(profile)
            return profile

    def synthesize_selected(self, profile_id: str, text: str, *, mark_synthetic=None) -> dict:
        """Generate native source speech, then convert to the explicitly selected voice."""
        if not isinstance(text, str) or not text.strip() or len(text) > 4000:
            raise ValueError("speech_text_must_be_1_to_4000_characters")
        if mark_synthetic is not None and type(mark_synthetic) is not bool:
            raise ValueError("invalid_synthetic_marker")
        profile = self.store.load(profile_id)
        ck, _ = verified_checkpoint(profile, profile_id, self.workdir)
        if not self.doctor().get("ready"):
            raise RuntimeError("conversion_engine_not_ready")
        # No source audio is returned to the caller if the selected conversion fails.
        source = self.runner.synthesize(text, mode="native_tts", mark_synthetic=mark_synthetic)
        if not source.get("ok") or not source.get("artifact_id"):
            raise RuntimeError("native_speech_source_failed")
        source_path = self.runner.artifact_path(source["artifact_id"])
        if not source_path or not source_path.is_file():
            raise RuntimeError("native_speech_source_missing")
        converted = self.convert(profile_id, source_path,
                                 expected_checkpoint=(ck["id"], ck["sha256"]),
                                 preserve_source_dynamics=True)
        # Analyse the converted artifact, never the source TTS or its text.
        jaw = None
        jaw_status = "unavailable"
        try:
            final_path = self.runner.artifact_path(converted["artifact_id"])
            if final_path is not None:
                jaw = jaw_envelope(final_path)
                jaw_status = "ready"
        except ValueError as exc:
            if str(exc) == "jaw_audio_insufficient_dynamic_range":
                jaw_status = "insufficient_dynamic_range"
        except (OSError, EOFError, wave.Error):
            # Unsupported audio must not prevent valid speech playback.
            pass
        return {**converted, "jaw_envelope": jaw, "jaw_envelope_status": jaw_status,
                "operation": "selected_profile_tts", "source_operation": "native_tts",
                "voice_profile_selected": True, "fallback": False,
                "source_artifact_id": source["artifact_id"],
                "checkpoint_id": ck["id"], "checkpoint_sha256": ck["sha256"],
                "timing_source": "final_audio_playback", "phoneme_alignment": False,
                "synthetic_marking_requested": source.get("synthetic_marking_requested", False),
                "synthetic_marking_applied": False}

    def align_final_speech(self, artifact_id: str, transcript: str, *,
                           dictionary: Path, acoustic_model: Path,
                           executable: str = "mfa") -> dict:
        """Opt-in engineering alignment for a verified converted artifact only.

        This does not enable facial rig parameters or claim human-reviewed
        alignment. No alignment is attempted on unverified/source TTS audio.
        """
        audio = self.runner.artifact_path(artifact_id)
        provenance = self.runner.provenance_path(artifact_id)
        if audio is None or provenance is None:
            raise ValueError("converted_artifact_provenance_required")
        try:
            record = json.loads(provenance.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ValueError("invalid_conversion_provenance") from exc
        if (not isinstance(record, dict) or
                record.get("artifact_id") != artifact_id or
                record.get("operation") != "voice_conversion" or
                not verify_record(record, audio).get("ok")):
            raise ValueError("unverified_conversion_artifact")
        alignment = run_mfa_alignment(audio, transcript, dictionary=dictionary,
                                      acoustic_model=acoustic_model,
                                      executable=executable)
        if (alignment["audio_sha256"] != record["output_sha256"] or
                not verify_record(record, audio).get("ok")):
            raise ValueError("conversion_artifact_changed_during_alignment")
        # The timeline planner takes the strict raw contract rather than the
        # enriched, already-validated alignment response.
        raw = {key: alignment[key] for key in (
            "schema", "audio_sha256", "transcript_sha256",
            "source", "engine", "segments")}
        intents = build_mouth_intents(raw, audio, transcript)
        return {"ok": True, "artifact_id": artifact_id,
                "alignment": alignment, "mouth_intents": intents,
                "alignment_diagnostics": alignment_diagnostics(alignment),
                "rig_activation_allowed": False,
                "human_reviewed": False}

    def convert(self, profile_id: str, source: Path, *, expected_checkpoint=None,
                preserve_source_dynamics: bool = False) -> dict:
        profile = self.store.load(profile_id)
        ck, checkpoint = verified_checkpoint(profile, profile_id, self.workdir)
        if expected_checkpoint is not None and expected_checkpoint != (ck["id"], ck["sha256"]):
            raise ValueError("selected_checkpoint_changed_during_speech")
        engine = resolve_engine(self.module_root, self.store.root)
        import tempfile
        import shutil
        source_sha256 = digest(source)
        with tempfile.TemporaryDirectory(dir=self.store.root, prefix="convert-") as temp:
            work = Path(temp)
            # Hash and process a private snapshot, not a path the caller can replace.
            staged_source = work / ("source" + source.suffix)
            shutil.copyfile(source, staged_source)
            if digest(staged_source) != source_sha256:
                raise ValueError("source_changed_during_conversion")
            spec = {"source": str(staged_source), "checkpoint": str(checkpoint), "checkpoint_sha256": ck["sha256"],
                    "backend_config": ck["backend_config"]}
            atomic_json(work / "spec.json", spec)
            completed = subprocess.run([sys.executable, str(Path(__file__).with_name("worker.py")), "--convert",
                                        "--engine", str(engine), "--spec", str(work / "spec.json"), "--work", str(work)],
                                       capture_output=True, text=True, timeout=300, check=False)
            if completed.returncode:
                raise ValueError("profile_conversion_failed")
            if digest(source) != source_sha256 or digest(staged_source) != source_sha256:
                raise ValueError("source_changed_during_conversion")
            output = work / "converted.wav"
            dynamics = (restore_source_dynamics(staged_source, output)
                        if preserve_source_dynamics else {"status": "not_requested", "method": None})
            audio = self.runner._validate_output(output)
            artifact_id = "voice_" + uuid.uuid4().hex
            self.runner.audio_root.mkdir(parents=True, exist_ok=True)
            self.runner.provenance_root.mkdir(parents=True, exist_ok=True)
            destination = self.runner.audio_root / (artifact_id + ".wav")
            try:
                shutil.copyfile(output, destination)
                record = build_conversion_record(
                    artifact_id=artifact_id, profile_id=profile_id, checkpoint_sha256=ck["sha256"],
                    source_sha256=source_sha256, output_sha256=digest(destination),
                    backend_config=ck["backend_config"], audio=audio,
                    postprocessing=dynamics["method"],
                    authorisation_record_id=profile.get("authorisation", {}).get("record_id"))
                atomic_json(self.runner.provenance_root / (artifact_id + ".provenance.json"), record)
            except Exception:
                destination.unlink(missing_ok=True)
                raise
        return {"ok": True, "artifact_id": artifact_id, "operation": "voice_conversion", **audio,
                "dynamics": dynamics,
                "quality_tier": "engineering", "profile_id": profile_id,
                "audio_url": f"/api/voice/audio?artifact_id={artifact_id}",
                "provenance_url": f"/api/voice/provenance?artifact_id={artifact_id}"}

    def export_profile(self, profile_id: str) -> bytes:
        import tempfile
        profile = self.store.load(profile_id)
        ck = next((c for c in profile["checkpoints"] if c["id"] == profile["selected_checkpoint"]), None)
        if not ck:
            return self.store.export_profile(profile_id)
        path = self.workdir(ck["id"]) / "checkpoint.pt"
        if digest(path) != ck["sha256"]:
            raise ValueError("checkpoint_integrity_failed")
        engine = resolve_engine(self.module_root, self.store.root)
        with tempfile.TemporaryDirectory(dir=self.store.root, prefix="export-") as temp:
            proc = subprocess.run([sys.executable, str(Path(__file__).with_name("worker.py")),
                                   "--engine", str(engine), "--work", temp, "--export-package", str(path),
                                   "--package-name", profile["name"]], capture_output=True, timeout=60)
            if proc.returncode:
                raise ValueError("safe_voice_export_failed_check_safetensors_installation")
            return (Path(temp) / "export.zvoice").read_bytes()

    def import_profile(self, source: Path) -> dict:
        import zipfile
        import shutil
        from .portable import inspect
        with zipfile.ZipFile(source) as archive:
            if set(archive.namelist()) == {"profile.json", "SHA256SUMS.json"}:
                return self.store.import_profile(source)
        metadata, _, _ = inspect(source)
        engine = resolve_engine(self.module_root, self.store.root)
        job_id = uuid.uuid4().hex
        work = self.workdir(job_id)
        work.mkdir(parents=True)
        profile = None
        try:
            proc = subprocess.run([sys.executable, str(Path(__file__).with_name("worker.py")),
                                   "--engine", str(engine), "--work", str(work), "--import-package", str(source)],
                                  capture_output=True, timeout=60)
            if proc.returncode:
                raise ValueError("portable_voice_validation_failed")
            result = json.loads((work / "import.json").read_text())
            profile = self.store.create(metadata.get("name", ""), True)
            checksum = digest(work / "checkpoint.pt")
            ck = {"id": job_id, "sha256": checksum, "epoch": result["epoch"], "quality_tier": "engineering",
                  "human_reviewed": False, "validation_mel_l1": None,
                  "backend_config": {"content_backend": "mfcc", "pitch_backend": "pyin", "vocoder_backend": "fallback"}}
            profile.update(checkpoints=[ck], selected_checkpoint=job_id, state="imported_unreviewed")
            self.store.save(profile)
            self.save_job({"id": job_id, "profile_id": profile["id"], "state": "imported",
                           "epoch": result["epoch"], "total_epochs": result["epoch"],
                           "dataset_sha256": None, "quality_tier": "engineering"})
            return {"profile": profile, "notice": "Voice weights imported and architecture checked. Quality remains unreviewed; original recordings and optimiser state are not included."}
        except Exception:
            with self.store.lock:
                if profile is not None:
                    if self.store.active_id() == profile["id"]:
                        atomic_json(self.store.root / "selection.json", {"profile_id": None})
                    shutil.rmtree(self.store.profile_dir(profile["id"]), ignore_errors=True)
                shutil.rmtree(work, ignore_errors=True)
            raise

    def close(self) -> None:
        self.closed = True
        for job in self.jobs():
            if job["state"] in ACTIVE:
                self.cancel(job["id"])
        self.pool.shutdown(wait=True, cancel_futures=True)
