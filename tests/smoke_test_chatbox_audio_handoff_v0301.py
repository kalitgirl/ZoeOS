from __future__ import annotations

import base64
import hashlib
import io
import json
import tempfile
import wave
from pathlib import Path

from zoeos_integration.chat_attachment_stager import ChatAttachmentStager
from zoeos_ui.runtime import ZoeVisualRuntime


def wav_bytes(seconds: float = 0.25, rate: int = 16000) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(rate)
        audio.writeframes(b"\x00\x00" * int(seconds * rate))
    return buffer.getvalue()


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp) / "attachments"
    stager = ChatAttachmentStager(root, max_bytes=2 * 1024 * 1024)
    runtime = ZoeVisualRuntime(attachment_stager=stager)
    raw = wav_bytes()
    attachment_id = "att_smoketest_001"

    begun = runtime.event(
        "attachment_begin",
        attachment_id=attachment_id,
        filename="source.wav",
        media_type="audio/wav",
        size_bytes=len(raw),
        slot="source",
    )
    assert begun["ok"] is True

    midpoint = len(raw) // 2
    for index, chunk in enumerate((raw[:midpoint], raw[midpoint:])):
        progress = runtime.event(
            "attachment_chunk",
            attachment_id=attachment_id,
            chunk_index=index,
            data_base64=base64.b64encode(chunk).decode("ascii"),
        )
        assert progress["ok"] is True

    digest = hashlib.sha256(raw).hexdigest()
    committed = runtime.event("attachment_commit", attachment_id=attachment_id, sha256=digest)
    attachment = committed["attachment"]
    staged_path = Path(attachment["path"])
    assert staged_path.exists()
    assert staged_path.read_bytes() == raw
    assert attachment["sha256"] == digest
    assert attachment["category"] == "audio"
    assert attachment["context"]["persistence"] == "conversation"
    assert attachment["context"]["extracted_metadata"]["slot"] == "source"

    cancelled = runtime.event("attachment_cancel", attachment_id=attachment_id)
    assert cancelled["ok"] is True
    assert not staged_path.exists()

root = Path(__file__).resolve().parents[1]
html = (root / "zoeos_ui/web/index.html").read_text(encoding="utf-8")
js = (root / "zoeos_ui/web/voice-attachments.js").read_text(encoding="utf-8")
skill = (root / "skills/voicegen/SKILL.md").read_text(encoding="utf-8")
assert 'id="attachBtn"' in html
assert 'id="chatAttachmentInput"' in html
assert '/web/voice-attachments.js' in html
assert '384 * 1024' in js
assert '/api/voice/isolate' in js
assert '/api/voice/convert' in js
assert 'attachment_begin' in js and 'attachment_commit' in js and 'attachment_cancel' in js
assert 'source first, optional target/reference voice second' in skill

print(json.dumps({
    "chatbox_chunked_audio_staging": "pass",
    "chatbox_attachment_sha256": "pass",
    "chatbox_conversation_cleanup": "pass",
    "chatbox_voice_isolation_handoff": "pass",
    "chatbox_voice_conversion_handoff": "pass",
    "phone_safe_sub_megabyte_chunks": "pass",
}, indent=2))
