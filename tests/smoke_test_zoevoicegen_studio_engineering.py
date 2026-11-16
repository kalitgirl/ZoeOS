"""Opt-in real CPU smoke test with synthetic signals, not a person's voice.

Run directly with the documented engineering dependencies. No pretrained model
is downloaded. The fast contract suite does not run this optional test.
"""
from __future__ import annotations
import base64
import hashlib
import io
import json
import math
import os
import shutil
from pathlib import Path
import struct
import sys
import tempfile
import time
import wave
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from modules.ZoeVoiceGen.studio.service import Studio
from modules.ZoeVoiceGen.studio.store import digest
from skills.voicegen.runner import ZoeVoiceGenRunner


def fixture(path: Path, pitch: float) -> bytes:
    rate = 44100
    with wave.open(str(path), 'wb') as audio:
        audio.setparams((1, 2, rate, 0, 'NONE', 'not compressed'))
        frames = bytearray()
        for index in range(int(rate * 2.4)):
            t = index / rate
            envelope = .2 * min(t * 15, 1, (2.4 - t) * 15)
            envelope *= .65 + .35 * math.sin(2 * math.pi * 2 * t) ** 2
            signal = sum(math.sin(2 * math.pi * pitch * n * t) / n for n in range(1, 5))
            frames.extend(struct.pack('<h', int(32767 * envelope * signal)))
        audio.writeframes(frames)
    return path.read_bytes()


def await_job(studio: Studio, job_id: str, timeout: int = 240) -> dict:
    deadline, prior = time.monotonic() + timeout, None
    while time.monotonic() < deadline:
        job = studio.job(job_id)
        state = (job['state'], job.get('epoch'))
        if state != prior:
            print('JOB', state, flush=True)
            prior = state
        if job['state'] not in {'queued', 'preparing', 'extracting', 'training', 'validating'}:
            assert job['state'] == 'completed', job
            return job
        time.sleep(.2)
    studio.cancel(job_id)
    raise TimeoutError('Engineering training smoke test exceeded its bound')


def main() -> None:
    with tempfile.TemporaryDirectory(prefix='zvg-engineering-') as folder:
        root = Path(folder)
        runner = ZoeVoiceGenRunner(root / 'runtime')
        studio = Studio(ROOT / 'modules/ZoeVoiceGen', runner.runtime_root, runner)
        try:
            assert studio.doctor()['ready'], studio.doctor()
            profile = studio.store.create('Synthetic engineering test only', True)
            for index, pitch in enumerate([185., 225.]):
                path = root / f'fixture{index}.wav'
                raw = fixture(path, pitch)
                upload = studio.store.begin(profile['id'], path.name, len(raw))
                for chunk_index, start in enumerate(range(0, len(raw), upload['chunk_bytes'])):
                    data = base64.b64encode(raw[start:start + upload['chunk_bytes']]).decode()
                    studio.store.chunk(upload['upload_id'], chunk_index, data)
                studio.store.commit(upload['upload_id'], hashlib.sha256(raw).hexdigest())
            job = studio.start(profile['id'], 1, 1, confirmed=True, clean_voice_confirmed=True)
            completed = await_job(studio, job['id'])
            assert completed['result']['validation_split'] == 'held_out_original_recording'
            assert completed['result']['human_reviewed'] is False
            assert digest(studio.workdir(job['id']) / 'checkpoint.pt') == completed['checkpoint_sha256']
            studio.store.select(profile['id'])
            # A fresh Studio must recover the selected voice without retraining.
            studio.close()
            studio = Studio(ROOT / 'modules/ZoeVoiceGen', runner.runtime_root, runner)
            assert studio.store.active_id() == profile['id']
            status = studio.voice_health()['operations']['voice_conversion']
            assert status['ready'] and status['checkpoint_id'] == job['id']
            converted = studio.convert(profile['id'], root / 'fixture1.wav')
            assert converted['sample_rate'] == 44100 and converted['duration_seconds'] > 0
            assert runner.artifact_path(converted['artifact_id']).is_file()
            # Opt-in CI evidence only: this fixture is synthetic, never user audio.
            evidence = os.environ.get("ZOEVOICEGEN_SYNTHETIC_EVIDENCE_DIR")
            if evidence:
                destination = Path(evidence)
                destination.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(runner.artifact_path(converted['artifact_id']), destination / "synthetic_converted.wav")
                (destination / "conversion.json").write_text(json.dumps({
                    "fixture": "synthetic_harmonic_signals_not_a_cloned_person",
                    "sample_rate": converted["sample_rate"],
                    "duration_seconds": converted["duration_seconds"],
                    "quality_tier": "engineering",
                    "human_voice_quality_evaluated": False,
                    "checkpoint_sha256": completed["checkpoint_sha256"],
                    "validation_mel_l1": completed["result"]["validation_mel_l1"],
                    "output_sha256": digest(destination / "synthetic_converted.wav"),
                }, indent=2) + "\n")
            package = studio.export_profile(profile['id'])
            with zipfile.ZipFile(io.BytesIO(package)) as archive:
                assert set(archive.namelist()) == {'profile.json', 'checkpoint.json', 'model.safetensors', 'SHA256SUMS.json'}
            path = root / 'synthetic.zvoice'
            path.write_bytes(package)
            imported = studio.import_profile(path)['profile']
            assert imported['state'] == 'imported_unreviewed' and not imported['samples']
            # The portable package must preserve every tensor, not just load.
            import torch
            original_path = studio.workdir(job['id']) / 'checkpoint.pt'
            restored_path = studio.workdir(imported['selected_checkpoint']) / 'checkpoint.pt'
            original = torch.load(original_path, map_location='cpu', weights_only=True)
            restored = torch.load(restored_path, map_location='cpu', weights_only=True)
            assert original['config'] == restored['config']
            assert original['epoch'] == restored['epoch']
            assert set(original['model']) == set(restored['model'])
            assert all(torch.equal(tensor, restored['model'][name])
                       for name, tensor in original['model'].items())
            assert 'optimizer' not in restored
            assert studio.convert(imported['id'], root / 'fixture1.wav')['ok']
            # Corrupt a package without changing its manifest; reject before import.
            from modules.ZoeVoiceGen.studio.portable import inspect
            tampered = root / 'tampered.zvoice'
            with zipfile.ZipFile(io.BytesIO(package)) as archive, zipfile.ZipFile(tampered, 'w') as bad:
                for name in archive.namelist():
                    data = archive.read(name)
                    bad.writestr(name, data + b'x' if name == 'model.safetensors' else data)
            try:
                inspect(tampered)
            except ValueError as exc:
                assert str(exc) == 'voice_package_checksum_mismatch'
            else:
                raise AssertionError('corrupted portable model accepted')
            resumed = studio.start(profile['id'], 2, 1, confirmed=True, clean_voice_confirmed=True, resume_job_id=job['id'])
            assert await_job(studio, resumed['id'])['epoch'] == 2
            resumed_model = torch.load(studio.workdir(resumed['id']) / 'checkpoint.pt',
                                       map_location='cpu', weights_only=True)
            assert resumed_model['epoch'] == 1
            assert any(not torch.equal(tensor, resumed_model['model'][name])
                       for name, tensor in original['model'].items())
            assert digest(original_path) == completed['checkpoint_sha256']
            cancelling = studio.start(profile['id'], 200, 1, confirmed=True, clean_voice_confirmed=True)
            assert studio.cancel(cancelling['id'])['state'] == 'cancelled'
            assert not any(c['id'] == cancelling['id'] for c in studio.store.load(profile['id'])['checkpoints'])
            print(json.dumps({'ok': True, 'fixture': 'synthetic_harmonic_signals_not_a_cloned_person',
                              'training': True, 'held_out_validation': True, 'conversion': True,
                              'safe_package_roundtrip': True, 'resume': True, 'cancellation': True,
                              'sample_rate': 44100, 'quality_tier': 'engineering',
                              'human_voice_quality_evaluated': False}, indent=2), flush=True)
        finally:
            studio.close()


if __name__ == '__main__':
    main()
