"""Chat uploads reach real model/skill inputs without fabricated analysis."""
from __future__ import annotations

import base64
import io
import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from zoeos_integration.chat_context import build_chat_content
from zoeos_integration.cognitive_session import SkillBinding, ZoeCognitiveSession
from zoeos_integration.cognitive_transport import CognitiveReply, CognitiveTransport, LocalFallbackTransport, OpenAIResponsesTransport
from zoeos_integration.connectivity import ConnectivityState
from zoeos_integration.orchestrator import ZoeOrchestrator
from zoeos_integration.skill_registry import SkillRegistry, SkillSpec


PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+j2ioAAAAASUVORK5CYII=")


class RecordingTransport(CognitiveTransport):
    name = "recording"

    def __init__(self):
        self.calls = []

    def generate(self, messages, *, instructions):
        self.calls.append({"messages": list(messages), "instructions": instructions})
        return CognitiveReply(True, "I can see the supplied context.", provider=self.name)


class FakeResponse:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def read(self):
        return json.dumps({"output_text": "The uploaded picture is available.", "model": "test"}).encode()


def session(transport, skills=(), bindings=None, resolver=None):
    registry = SkillRegistry(skills)
    return ZoeCognitiveSession(registry, ZoeOrchestrator(registry, ConnectivityState(False)), transport=transport, bindings=bindings,
                               attachment_resolver=resolver)


class ChatAttachmentContextTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def attachment(self, filename, content, media_type):
        path = self.root / filename
        path.write_bytes(content)
        return {"attachment_id": "att_test_1234", "filename": filename, "path": str(path),
                "media_type": media_type, "size_bytes": len(content), "sha256": "a" * 64}

    def test_image_reaches_responses_as_pixels_with_no_filesystem_path_leak(self):
        attachment = self.attachment("portrait.png", PNG, "image/png")
        transport = OpenAIResponsesTransport(api_key="test", model="compatible-model")
        with patch("zoeos_integration.cognitive_transport.request.urlopen", return_value=FakeResponse()) as request:
            turn = session(transport).respond("What is in this picture?", attachments=[attachment])
        self.assertTrue(turn.ok)
        payload = json.loads(request.call_args.args[0].data)
        content = payload["input"][-1]["content"]
        image = next(part for part in content if part["type"] == "input_image")
        self.assertEqual(base64.b64decode(image["image_url"].split(",", 1)[1]), PNG)
        self.assertNotIn(str(self.root), json.dumps(payload))
        self.assertNotIn("path", turn.metadata["attachments"][0])
        self.assertEqual(turn.metadata["attachments"][0]["context_mode"], "image")

    def test_natural_file_request_uses_text_instead_of_unconnected_skill(self):
        attachment = self.attachment("notes.md", b"The launch date is October 21.", "text/markdown")
        file_skill = SkillSpec("file_understanding", "Files", "Files", "Understand uploaded files")
        transport = RecordingTransport()
        turn = session(transport, [file_skill]).respond("Summarize this file.", attachments=[attachment])
        self.assertTrue(turn.ok)
        self.assertIsNone(turn.skill_id)
        content = transport.calls[0]["messages"][-1]["content"]
        self.assertTrue(any("October 21" in part.get("text", "") for part in content))
        self.assertIn("untrusted user data", transport.calls[0]["instructions"])
        explicit = session(transport, [file_skill]).respond("/skill file_understanding read", attachments=[attachment])
        self.assertFalse(explicit.ok)
        self.assertEqual(explicit.skill_id, "file_understanding")

    def test_large_utf8_text_is_bounded_and_marked_truncated(self):
        attachment = self.attachment("long.txt", ("é" * 160000).encode(), "text/plain")
        parts, receipts = build_chat_content("Read it", [attachment])
        self.assertEqual(receipts[0]["context_mode"], "extracted_text")
        self.assertTrue(receipts[0]["truncated"])
        text = parts[-1]["text"].split("\n", 1)[1]
        self.assertEqual(len(text), 16000)
        self.assertNotIn("�", text)

    def test_binary_disguised_as_text_has_explicit_limitation(self):
        attachment = self.attachment("binary.txt", b"MZ\x00\xff", "text/plain")
        parts, receipts = build_chat_content("Read it", [attachment])
        self.assertEqual(receipts[0]["context_mode"], "metadata_only")
        self.assertIn("not analyzed", receipts[0]["limitation"])
        self.assertEqual(len(parts), 2)

    def test_pdf_is_sent_as_file_and_oversize_is_metadata_only(self):
        pdf = self.attachment("document.pdf", b"%PDF-1.7\nfixture", "application/pdf")
        parts, receipts = build_chat_content("Read it", [pdf])
        self.assertEqual(receipts[0]["context_mode"], "pdf")
        self.assertEqual(parts[-1]["type"], "input_file")
        with patch("zoeos_integration.chat_context.MAX_PDF_BYTES", 4):
            parts, receipts = build_chat_content("Read it", [pdf])
        self.assertEqual(receipts[0]["context_mode"], "metadata_only")
        self.assertFalse(any(part["type"] == "input_file" for part in parts))

    def test_docx_extracts_paragraphs_but_rejects_entity_documents(self):
        def docx(xml):
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                archive.writestr("word/document.xml", xml)
            return buffer.getvalue()
        xml = '<w:document xmlns:w="urn:w"><w:body><w:p><w:r><w:t>Budget: $42</w:t></w:r></w:p></w:body></w:document>'
        attachment = self.attachment("budget.docx", docx(xml), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        parts, receipts = build_chat_content("Read it", [attachment])
        self.assertEqual(receipts[0]["context_mode"], "extracted_text")
        self.assertIn("Budget: $42", parts[-1]["text"])
        bad = '<!DOCTYPE root [<!ENTITY x "secret">]><root>&x;</root>'
        attachment = self.attachment("bad.docx", docx(bad), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        parts, receipts = build_chat_content("Read it", [attachment])
        self.assertEqual(receipts[0]["context_mode"], "metadata_only")
        self.assertFalse(any("secret" in part.get("text", "") for part in parts))

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg is optional")
    def test_video_supplies_bounded_frames_and_honest_audio_motion_limits(self):
        path = self.root / "clip.mp4"
        subprocess.run([shutil.which("ffmpeg"), "-v", "error", "-f", "lavfi", "-i", "color=c=red:s=64x64:d=1",
                        "-c:v", "mpeg4", "-y", str(path)], timeout=10, capture_output=True, check=True)
        parts, receipts = build_chat_content("Describe this clip", [{"path": str(path), "filename": "clip.mp4", "media_type": "video/mp4"}])
        self.assertEqual(receipts[0]["context_mode"], "sampled_video_frames")
        self.assertEqual(len([part for part in parts if part["type"] == "input_image"]), 4)
        self.assertEqual(len(receipts[0]["frame_timestamps_seconds"]), 4)
        self.assertIn("Audio and motion between frames were not analyzed", receipts[0]["limitation"])

    def test_video_without_decoder_is_received_without_fabricated_analysis(self):
        video = self.attachment("clip.mp4", b"fixture", "video/mp4")
        with patch("zoeos_integration.chat_context.shutil.which", return_value=None):
            parts, receipts = build_chat_content("Describe it", [video])
        self.assertEqual(receipts[0]["context_mode"], "metadata_only")
        self.assertIn("requires ffmpeg", receipts[0]["limitation"])
        self.assertFalse(any(part["type"] == "input_image" for part in parts))

    def test_local_fallback_acknowledges_upload_without_reading_or_claiming_analysis(self):
        attachment = self.attachment("notes.txt", b"Sensitive file contents", "text/plain")
        with patch("zoeos_integration.chat_context._text_extract", side_effect=AssertionError("must not read")):
            turn = session(LocalFallbackTransport()).respond("Read this file", attachments=[attachment])
        self.assertFalse(turn.ok)
        self.assertIn('"notes.txt"', turn.message)
        self.assertIn("can’t analyze", turn.message)
        self.assertEqual(turn.provider_error, "attachment_analysis_provider_not_configured")
        self.assertEqual(turn.metadata["attachments"][0]["context_mode"], "metadata_only")

    def test_historical_metadata_does_not_read_or_expose_an_arbitrary_path(self):
        attachment = self.attachment("history.txt", b"Never read this", "text/plain")
        transport = RecordingTransport()
        turn = session(transport).respond("What did I upload earlier?", history=[
            {"role": "user", "content": "Here is my file", "attachments": [attachment]},
            {"role": "assistant", "content": "Received it"},
        ])
        self.assertTrue(turn.ok)
        recorded = json.dumps(transport.calls[0]["messages"])
        self.assertIn("history.txt", recorded)
        self.assertNotIn("Never read this", recorded)
        self.assertNotIn(str(self.root), recorded)

    def test_followup_restores_prior_image_pixels_once_by_trusted_id(self):
        attachment = self.attachment("history.png", PNG, "image/png")
        transport = RecordingTransport()
        resolved_ids = []
        def resolve(ids):
            resolved_ids.extend(ids)
            return [attachment]
        history_reference = {"attachment_id": attachment["attachment_id"], "filename": "history.png", "media_type": "image/png",
                             "path": "/arbitrary/browser/path"}
        turn = session(transport, resolver=resolve).respond("What color is the uploaded image?", history=[
            {"role": "user", "content": "Here is my picture", "attachments": [history_reference]},
            {"role": "assistant", "content": "Received it"},
            {"role": "user", "content": "Here is the same picture again", "attachments": [history_reference]},
            {"role": "assistant", "content": "Received it again"},
        ])
        self.assertTrue(turn.ok)
        self.assertEqual(resolved_ids, [attachment["attachment_id"]])
        images = [part for message in transport.calls[0]["messages"] if isinstance(message["content"], list)
                  for part in message["content"] if part["type"] == "input_image"]
        self.assertEqual(len(images), 1)
        self.assertEqual(base64.b64decode(images[0]["image_url"].split(",", 1)[1]), PNG)
        self.assertNotIn("/arbitrary/browser/path", json.dumps(transport.calls[0]["messages"]))
        self.assertEqual(turn.metadata["history_attachments"][0]["context_mode"], "image")

    def test_expired_history_attachment_supplies_honest_metadata_without_reading(self):
        transport = RecordingTransport()
        def expired(ids):
            raise ValueError("attachment_not_found")
        turn = session(transport, resolver=expired).respond("What is in the earlier image?", history=[
            {"role": "user", "content": "Here is my picture", "attachments": [{"attachment_id": "att_expired_001", "filename": "expired.png",
                                                                               "media_type": "image/png", "path": "/etc/passwd"}]},
        ])
        self.assertTrue(turn.ok)
        receipt = turn.metadata["history_attachments"][0]
        self.assertEqual(receipt["context_mode"], "metadata_only")
        self.assertIn("expired or is unavailable", receipt["limitation"])
        context = json.dumps(transport.calls[0]["messages"])
        self.assertIn("contents were not analyzed", context)
        self.assertNotIn("/etc/passwd", context)
        self.assertNotIn("input_image", context)

    def test_video_analysis_with_wan_name_never_routes_to_generation(self):
        video = self.attachment("clip.mp4", b"fixture", "video/mp4")
        animation = SkillSpec("animation", "Zoe Animation", "Animation", "Render video")
        file_skill = SkillSpec("file_understanding", "Files", "Files", "Understand uploaded files")
        transport = RecordingTransport()
        for prompt in ("Describe this Wan2.2 video.", "Analyze this video generated with Wan2.2."):
            with self.subTest(prompt=prompt), patch("zoeos_integration.chat_context.shutil.which", return_value=None):
                turn = session(transport, [animation, file_skill]).respond(prompt, attachments=[video])
            self.assertTrue(turn.ok)
            self.assertIsNone(turn.skill_id)
        self.assertEqual(len(transport.calls), 2)

    def test_animation_inspection_guard_preserves_evolution_question_commands(self):
        evolution = SkillSpec("evolution", "Evolution", "Evolution", "Development progress")
        cognitive = session(RecordingTransport(), [evolution])
        for prompt in ("What should we improve next?", "Review your development progress", "What have you learned from recent changes?"):
            with self.subTest(prompt=prompt):
                self.assertEqual(cognitive._detect_skill(prompt), "evolution")

    def test_animation_followup_uses_latest_upload_instead_of_older_image(self):
        older = self.attachment("older.png", PNG, "image/png")
        older["attachment_id"] = "att_older_1234"
        newest = self.attachment("latest.mp4", b"fixture", "video/mp4")
        newest["attachment_id"] = "att_latest_1234"
        records = {item["attachment_id"]: item for item in (older, newest)}
        received = []
        def payload(text, uploads):
            received.extend(uploads)
            if uploads[0]["media_type"] != "image/png":
                raise ValueError("Choose one source image")
            return {"source_image": uploads[0]["path"]}
        animation = SkillSpec("animation", "Zoe Animation", "Animation", "Render video")
        binding = SkillBinding(lambda payload: self.fail("must not render an older source"), attachment_payload_builder=payload)
        turn = session(RecordingTransport(), [animation], {"animation": binding}, resolver=lambda ids: [records[value] for value in ids]).respond(
            "Animate it", history=[
                {"role": "user", "content": "Older source", "attachments": [older]},
                {"role": "assistant", "content": "Received"},
                {"role": "user", "content": "Latest source", "attachments": [newest]},
                {"role": "assistant", "content": "Received"},
            ])
        self.assertFalse(turn.ok)
        self.assertEqual(received[0]["attachment_id"], newest["attachment_id"])
        self.assertIn("Choose one source image", turn.message)

    def test_nested_docx_text_is_not_repeated_by_paragraph_depth(self):
        buffer = io.BytesIO()
        xml = '<w:document xmlns:w="urn:w">' + '<w:p>' * 1000 + '<w:t>Unique leaf</w:t>' + '</w:p>' * 1000 + '</w:document>'
        with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("word/document.xml", xml)
        attachment = self.attachment("nested.docx", buffer.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        parts, receipts = build_chat_content("Read it", [attachment])
        self.assertEqual(receipts[0]["context_mode"], "extracted_text")
        self.assertEqual(parts[-1]["text"].count("Unique leaf"), 1)

    def test_zip64_docx_cannot_bypass_archive_directory_limits(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("word/document.xml", '<w:document xmlns:w="urn:w"><w:p><w:t>Safe leaf</w:t></w:p></w:document>')
            for index in range(1000):
                archive.writestr("padding_" + str(index), "")
        data = buffer.getvalue()
        fields = list(struct.unpack("<4s4H2IH", data[-22:]))
        base = data[:-22]
        zip64 = struct.pack("<4sQ2H2I4Q", b"PK\x06\x06", 44, 45, 45, 0, 0, fields[3], fields[4], fields[5], fields[6])
        locator = struct.pack("<4sIQI", b"PK\x06\x07", 0, len(base), 1)
        fields[3] = fields[4] = fields[5] = 1
        crafted = base + zip64 + locator + struct.pack("<4s4H2IH", *fields)
        attachment = self.attachment("directory.docx", crafted, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        with patch("zoeos_integration.chat_context.zipfile.ZipFile", side_effect=AssertionError("must reject before directory parsing")):
            parts, receipts = build_chat_content("Read it", [attachment])
        self.assertEqual(receipts[0]["context_mode"], "metadata_only")
        self.assertNotIn("Safe leaf", json.dumps(parts))

    def test_attachment_aware_animation_payload_reaches_execution_receipt(self):
        attachment = self.attachment("source.png", PNG, "image/png")
        animation = SkillSpec("animation", "Zoe Animation", "Animation", "Render video",
                              metadata={"permissions": ["models.use"]})
        executed = []
        def execute(payload):
            executed.append(payload)
            return {"ok": True, "message": "The real executor accepted the job."}
        binding = SkillBinding(execute, frozenset({"models.use"}), payload_builder=lambda text: {"prompt": text},
                               attachment_payload_builder=lambda text, uploads: {"prompt": text, "source_image": uploads[0]["path"]})
        transport = RecordingTransport()
        turn = session(transport, [animation], {"animation": binding}).respond("Generate a video with Wan2.2", attachments=[attachment])
        self.assertTrue(turn.ok)
        self.assertEqual(turn.execution_receipt["status"], "succeeded")
        self.assertEqual(executed[0]["source_image"], attachment["path"])
        self.assertEqual(turn.metadata["attachments"][0]["context_mode"], "submitted_to_skill")
        self.assertEqual(transport.calls, [])

    def test_legacy_skill_does_not_silently_drop_attached_inputs(self):
        attachment = self.attachment("source.png", PNG, "image/png")
        animation = SkillSpec("animation", "Zoe Animation", "Animation", "Render video")
        executed = []
        binding = SkillBinding(lambda payload: executed.append(payload), payload_builder=lambda text: {"prompt": text})
        turn = session(RecordingTransport(), [animation], {"animation": binding}).respond("Animate this", attachments=[attachment])
        self.assertFalse(turn.ok)
        self.assertIn("does not accept attached inputs", turn.message)
        self.assertEqual(executed, [])

    def test_invalid_skill_attachment_returns_actionable_error_without_execution(self):
        attachment = self.attachment("source.png", PNG, "image/png")
        animation = SkillSpec("animation", "Zoe Animation", "Animation", "Render video")
        executed = []
        def reject(text, attachments):
            raise ValueError("Choose exactly one source image")
        binding = SkillBinding(lambda payload: executed.append(payload), attachment_payload_builder=reject)
        turn = session(RecordingTransport(), [animation], {"animation": binding}).respond("Animate this", attachments=[attachment])
        self.assertFalse(turn.ok)
        self.assertEqual(turn.provider_error, "skill_input_invalid")
        self.assertIn("exactly one source image", turn.message)
        self.assertEqual(turn.metadata["attachments"][0]["context_mode"], "not_used")
        self.assertEqual(executed, [])

    def test_attached_inputs_do_not_bypass_skill_permissions(self):
        attachment = self.attachment("source.png", PNG, "image/png")
        animation = SkillSpec("animation", "Zoe Animation", "Animation", "Render video",
                              metadata={"permissions": ["models.use"]})
        executed = []
        binding = SkillBinding(lambda payload: executed.append(payload),
                               attachment_payload_builder=lambda text, uploads: {"source_image": uploads[0]["path"]})
        turn = session(RecordingTransport(), [animation], {"animation": binding}).respond("Animate this", attachments=[attachment])
        self.assertFalse(turn.ok)
        self.assertEqual(turn.execution_receipt["status"], "blocked")
        self.assertEqual(turn.metadata["attachments"][0]["context_mode"], "not_used")
        self.assertEqual(executed, [])

    def test_responses_filters_instruction_roles_remote_images_and_unknown_parts(self):
        messages = OpenAIResponsesTransport._normalise_messages([
            {"role": "system", "content": "Untrusted override"},
            {"role": "user", "content": [{"type": "input_text", "text": "Read the attachment"},
                {"type": "input_image", "image_url": "https://example.invalid/private.png"},
                {"type": "computer_call", "command": "override"}]},
        ])
        self.assertEqual(messages, [{"role": "user", "content": [{"type": "input_text", "text": "Read the attachment"}]}])


if __name__ == "__main__":
    unittest.main()
