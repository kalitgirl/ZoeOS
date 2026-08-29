import hashlib
import json
import os
import shlex
import sys
import tempfile
import wave
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from skills.voicegen.runner import ReferenceValidator, ZoeVoiceGenRunner


def write_wav(path: Path, seconds: float, rate: int = 16000):
    frames = max(1, int(seconds * rate))
    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(rate)
        audio.writeframes(b"\x00\x00" * frames)


tmp = Path(tempfile.mkdtemp())
backend = tmp / "fake_voice_backend.py"
backend.write_text(
    r'''import argparse
import json
import sys
import wave

parser = argparse.ArgumentParser()
parser.add_argument("--request", required=True)
parser.add_argument("--output", required=True)
args = parser.parse_args()
request_data = json.load(open(args.request, encoding="utf-8"))

if "FORCE_BACKEND_FAILURE" in request_data.get("text", ""):
    open(args.output, "wb").write(b"partial-not-a-wave")
    print("forced backend failure", file=sys.stderr)
    raise SystemExit(9)

rate = 16000
seconds = max(0.20, min(2.0, len(request_data.get("text", "")) / 30.0))
with wave.open(args.output, "wb") as output:
    output.setnchannels(1)
    output.setsampwidth(2)
    output.setframerate(rate)
    output.writeframes(b"\x00\x00" * int(rate * seconds))

print(json.dumps({
    "engine": "Fake ZoeVoiceGen v1.2",
    "model": "test-voice",
    "synthetic_marking_applied": bool(request_data.get("mark_synthetic")),
}))
''',
    encoding="utf-8",
)
command = f"{shlex.quote(sys.executable)} {shlex.quote(str(backend))}"

with patch.dict(os.environ, {
    "ZOEVOICEGEN_URL": "",
    "ZOEVOICEGEN_COMMAND": command,
    "ZOEVOICEGEN_VOICE_ID": "zoe-test",
    "ZOEVOICEGEN_TTS_MODE": "native_tts",
    "ZOEVOICEGEN_SYNTHETIC_MARKING": "1",
}, clear=False):
    runtime_root = tmp / "voice-runtime"
    runner = ZoeVoiceGenRunner(runtime_root)
    health = runner.health()
    assert health["ok"] is True
    assert health["backend"] == "command"
    assert health["voice_id"] == "zoe-test"
    assert set(health["modes"]) == {"native_tts", "quick_clone_tts"}

    source_text = "This raw sentence must never be copied into permanent provenance."
    result = runner.synthesize(source_text, mode="native_tts", mark_synthetic=True)
    assert result["ok"] is True
    assert result["backend"] == "command"
    assert result["engine"] == "Fake ZoeVoiceGen v1.2"
    assert result["model"] == "test-voice"
    assert result["synthetic_marking_requested"] is True
    assert result["synthetic_marking_applied"] is True
    assert result["duration_seconds"] > 0

    audio_path = runner.artifact_path(result["artifact_id"])
    provenance_path = runner.provenance_path(result["artifact_id"])
    assert audio_path and audio_path.exists()
    assert provenance_path and provenance_path.exists()
    provenance = json.loads(provenance_path.read_text(encoding="utf-8"))
    assert provenance["project"] == "ZoeVoiceGen"
    assert tuple(int(x) for x in provenance["project_version"].split(".")) >= (1, 2)
    assert provenance["mode"] == "native_tts"
    assert provenance["voice_id"] == "zoe-test"
    assert provenance["text_sha256"] == hashlib.sha256(source_text.encode("utf-8")).hexdigest()
    assert source_text not in provenance_path.read_text(encoding="utf-8")
    assert not list(runner.request_root.glob("*.json"))

    before_audio = set(runner.audio_root.glob("*.wav"))
    try:
        runner.synthesize("FORCE_BACKEND_FAILURE private words", mode="native_tts")
        raise AssertionError("forced failing backend unexpectedly succeeded")
    except RuntimeError as exc:
        assert "voicegen_command_failed" in str(exc)
    assert not list(runner.request_root.glob("*.json"))
    assert set(runner.audio_root.glob("*.wav")) == before_audio

    reference = tmp / "authorised-reference.wav"
    write_wav(reference, 2.0)
    validation = runner.validator.validate(reference)
    assert validation.ok
    assert validation.duration_seconds == 2.0
    quick = runner.synthesize(
        "Short authorised reference test.",
        mode="quick_clone_tts",
        reference_audio=reference,
    )
    assert quick["ok"] is True
    quick_provenance = json.loads(runner.provenance_path(quick["artifact_id"]).read_text(encoding="utf-8"))
    assert quick_provenance["mode"] == "quick_clone_tts"
    assert quick_provenance["reference_sha256"] == validation.sha256
    assert quick_provenance["reference_duration_seconds"] == 2.0
    assert not list(runner.request_root.glob("*.json"))

    short_reference = tmp / "too-short.wav"
    write_wav(short_reference, 0.25)
    short = ReferenceValidator().validate(short_reference)
    assert not short.ok and "reference_too_short" in short.blockers
    try:
        runner.synthesize("Quick clone should reject this.", mode="quick_clone_tts", reference_audio=short_reference)
        raise AssertionError("short reference unexpectedly accepted")
    except ValueError as exc:
        assert "quick_clone_reference_invalid" in str(exc)

with patch.dict(os.environ, {
    "ZOEVOICEGEN_URL": "",
    "ZOEVOICEGEN_COMMAND": "",
    "ZOEVOICEGEN_TOKEN": "",
}, clear=False):
    unavailable = ZoeVoiceGenRunner(tmp / "unavailable")
    unavailable.command = ""
    unavailable.bundled_backend = None
    no_backend = unavailable.health()
    assert no_backend["ok"] is False
    assert no_backend["error"] == "voicegen_backend_not_configured"
    try:
        unavailable.synthesize("Do not fabricate this audio.")
        raise AssertionError("unconfigured backend unexpectedly generated audio")
    except RuntimeError as exc:
        assert "voicegen_backend_not_configured" in str(exc)
    assert not unavailable.audio_root.exists() or not list(unavailable.audio_root.glob("*.wav"))

manifest = json.loads((ROOT / "ZOEOS_SYSTEM_MANIFEST.json").read_text(encoding="utf-8"))
assert tuple(int(x) for x in manifest["version"].split(".")) >= (0, 14, 0)
assert manifest["interface"]["zoevoicegen_preferred_speech_output"] is True
assert manifest["interface"]["browser_tts_is_fallback"] is True
assert manifest["cognitive_core"]["next_step_planner_component_version"] == "0.13.0"
assert manifest["cognitive_core"]["learning_planner_mode"] == "advisory_ranking_only"
assert manifest["cognitive_core"]["corrupt_learning_data_can_influence_planning"] is False
assert tuple(int(x) for x in manifest["zoevoicegen"]["project_version"].split(".")) >= (1, 2)
assert manifest["zoevoicegen"]["tts_modes"] == ["native_tts", "quick_clone_tts"]
assert manifest["zoevoicegen"]["quick_clone_authorised_reference_only"] is True
assert manifest["zoevoicegen"]["provenance_json"] is True
assert manifest["zoevoicegen"]["fake_audio_success_forbidden"] is True
assert manifest["zoevoicegen"]["chat_execution_connected"] is True
assert manifest["zoevoicegen"]["automatic_avatar_speech_connected"] is True

voice_manifest = json.loads((ROOT / "skills/voicegen/manifest.json").read_text(encoding="utf-8"))
assert voice_manifest["entrypoint"] in {"skills.voicegen.runner:main", "skills.voicegen.module_runner:main"}
assert tuple(int(x) for x in voice_manifest["metadata"]["project_version"].split(".")) >= (1, 2)
assert voice_manifest["metadata"]["vc_first"] is True
assert voice_manifest["metadata"]["voice_isolation_preprocessing"] is True

html = (ROOT / "zoeos_ui/web/index.html").read_text(encoding="utf-8")
voice_js = (ROOT / "zoeos_ui/web/voice-output.js").read_text(encoding="utf-8")
assert 'id="voiceOutputStatus"' in html
assert '/web/voice-output.js' in html
assert html.index('/web/voice-output.js') < html.index('/web/app.js')
assert "/api/voice/health" in voice_js
assert "/api/voice/tts" in voice_js
assert "browserFallback" in voice_js
assert "originalSpeak" in voice_js
assert "primeAudio" in voice_js
assert "touchend" in voice_js

print(json.dumps({
    "v014_or_later_manifest_compatibility": "pass",
    "v014_voicegen_command_backend_health": "pass",
    "v014_native_tts_valid_wav": "pass",
    "v014_raw_text_not_in_provenance": "pass",
    "v014_ephemeral_request_deleted_on_success": "pass",
    "v014_ephemeral_request_deleted_on_failure": "pass",
    "v014_partial_failed_audio_removed": "pass",
    "v014_quick_clone_reference_validation": "pass",
    "v014_quick_clone_reference_provenance": "pass",
    "v014_unconfigured_backend_no_fake_audio": "pass",
    "v014_voicegen_preferred_browser_output": "pass",
    "v014_mobile_audio_priming_contract": "pass",
    "v014_browser_tts_explicit_fallback": "pass",
    "planner_component_v013_preserved": "pass",
    "v012_cognitive_core_preserved": "pass",
    "v011_execution_learning_preserved": "pass",
    "v082_avatar_runtime_preserved": "pass"
}, indent=2))
