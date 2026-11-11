"""Storage and trust-boundary checks for general ChatBox uploads."""

from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from zoeos_integration.chat_upload_store import ChatUploadStore


class ChatUploadStoreTests(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.root = Path(self.scratch.name) / "attachments"
        self.store = ChatUploadStore(self.root)

    def upload(self, content=b"hello", name="note.txt", claimed_type="text/plain"):
        return self.store.upload(io.BytesIO(content), len(content), name, claimed_type)

    def test_upload_publishes_public_metadata_and_verified_local_path(self):
        content = b"hello, chat"
        public = self.upload(content)
        self.assertRegex(public["attachment_id"], r"^chat_[a-f0-9]{32}$")
        self.assertEqual(public["size_bytes"], len(content))
        self.assertEqual(public["sha256"], hashlib.sha256(content).hexdigest())
        self.assertEqual(public["kind"], "document")
        self.assertEqual(public["content_type"], "text/plain")
        self.assertEqual(public["url"], "/api/chat/attachments?attachment_id=" + public["attachment_id"])
        self.assertNotIn("path", public)
        trusted = self.store.get(public["attachment_id"])
        self.assertEqual(Path(trusted["path"]).read_bytes(), content)
        self.assertEqual(Path(trusted["path"]).parent, self.root)
        mirror = json.loads((self.root / (public["attachment_id"] + ".json")).read_text())
        self.assertEqual(mirror, public)
        self.assertEqual(set(path.suffix for path in self.root.iterdir()), {".json", ".bin"})
        if os.name == "posix":
            self.assertEqual(self.root.stat().st_mode & 0o777, 0o700)
            self.assertTrue(all(path.stat().st_mode & 0o777 == 0o600 for path in self.root.iterdir()))

    def test_filenames_strip_both_platform_paths_and_header_controls(self):
        for original in ("../../secrets/password.txt", r"C:\private\secret.txt", 'folder/a"\r\nInjected: yes.txt'):
            with self.subTest(original=original):
                metadata = self.upload(name=original)
                self.assertNotIn("/", metadata["name"])
                self.assertNotIn("\\", metadata["name"])
                self.assertNotIn('"', metadata["name"])
                self.assertTrue(all(ord(char) >= 32 and ord(char) != 127 for char in metadata["name"]))
                self.assertEqual(metadata["name"], metadata["filename"])
        self.assertEqual(self.upload(name="../..")["name"], "attachment.bin")
        self.assertEqual(self.upload(name="CON.txt")["name"], "_CON.txt")

    def test_invalid_ids_never_read_or_remove_browser_paths(self):
        outside = Path(self.scratch.name) / "secret.txt"
        outside.write_bytes(b"secret")
        for value in ("../secret.txt", str(outside), "chat_" + "f" * 31, "chat_" + "F" * 32, {}, None):
            for operation in (self.store.get, self.store.remove):
                with self.subTest(value=value, operation=operation.__name__):
                    with self.assertRaisesRegex(ValueError, "invalid_attachment_id"):
                        operation(value)
        self.assertEqual(outside.read_bytes(), b"secret")

    def test_size_limits_are_checked_before_reading(self):
        class Unreadable:
            def read(self, _):
                raise AssertionError("oversized upload must not be read")

        store = ChatUploadStore(self.root, max_bytes=5)
        with self.assertRaisesRegex(ValueError, "attachment_too_large"):
            store.upload(Unreadable(), 6, "large.dat", None)
        for invalid in (-1, True, "5", 5.1):
            with self.subTest(invalid=invalid):
                with self.assertRaisesRegex(ValueError, "invalid_attachment_size"):
                    store.upload(Unreadable(), invalid, "large.dat", None)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_incomplete_upload_leaves_no_file_or_metadata(self):
        with self.assertRaisesRegex(ValueError, "attachment_incomplete"):
            self.store.upload(io.BytesIO(b"part"), 5, "unfinished.txt", "text/plain")
        self.assertEqual(list(self.root.iterdir()), [])

    def test_failed_stream_leaves_no_file_or_metadata(self):
        class BrokenStream:
            def read(self, _):
                raise OSError("upload connection failed")

        with self.assertRaisesRegex(OSError, "upload connection failed"):
            self.store.upload(BrokenStream(), 5, "unfinished.txt", None)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_publication_failure_removes_completed_blob_and_temporary_metadata(self):
        original_link = os.link

        def fail_metadata_link(source, target, **kwargs):
            if target.endswith(".json"):
                raise OSError("metadata could not be published")
            return original_link(source, target, **kwargs)

        with patch("zoeos_integration.chat_upload_store.os.link", side_effect=fail_metadata_link):
            with self.assertRaisesRegex(OSError, "metadata could not be published"):
                self.upload()
        self.assertEqual(list(self.root.iterdir()), [])

    def test_misbehaving_stream_cannot_exceed_length(self):
        class OversizedRead:
            def read(self, _):
                return b"excessive"

        with self.assertRaisesRegex(ValueError, "attachment_size_exceeded"):
            self.store.upload(OversizedRead(), 3, "bad.dat", None)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_upload_does_not_consume_following_http_request(self):
        stream = io.BytesIO(b"bodyNEXT REQUEST")
        record = self.store.upload(stream, 4, "body.dat", None)
        self.assertEqual(record["size_bytes"], 4)
        self.assertEqual(stream.read(), b"NEXT REQUEST")

    def test_upload_reads_large_files_in_bounded_chunks(self):
        class TrackingStream(io.BytesIO):
            requested = []

            def read(self, size=-1):
                self.requested.append(size)
                return super().read(size)

        content = b"x" * (1024 * 1024 + 17)
        stream = TrackingStream(content)
        metadata = self.store.upload(stream, len(content), "binary.dat", None)
        self.assertEqual(stream.requested, [1024 * 1024, 17])
        self.assertEqual(metadata["sha256"], hashlib.sha256(content).hexdigest())

    def test_media_types_come_from_bytes_regardless_of_claimed_mime(self):
        examples = [
            (b"\x89PNG\r\n\x1a\ncontent", "image", "image/png"),
            (b"\xff\xd8\xffcontent", "image", "image/jpeg"),
            (b"GIF89acontent", "image", "image/gif"),
            (b"RIFF\x08\x00\x00\x00WEBPdata", "image", "image/webp"),
            (b"\x00\x00\x00\x18ftypisom\x00\x00\x00\x00isommp42", "video", "video/mp4"),
            (b"\x00\x00\x00\x14ftypqt  \x00\x00\x00\x00qt  ", "video", "video/quicktime"),
            (b"\x1a\x45\xdf\xa3\x9f\x42\x82\x84webmcontent", "video", "video/webm"),
        ]
        for content, category, media_type in examples:
            with self.subTest(media_type=media_type):
                record = self.upload(content, "unknown.bin", "text/html")
                self.assertEqual(record["category"], category)
                self.assertEqual(record["kind"], category)
                self.assertEqual(record["content_type"], media_type)
                self.assertEqual(record["media_type"], media_type)

    def test_active_content_and_spoofed_media_stay_downloadable_files(self):
        for name, claim in (("picture.png", "image/png"), ("movie.mp4", "video/mp4"),
                            ("page.html", "text/html"), ("icon.svg", "image/svg+xml")):
            with self.subTest(name=name):
                record = self.upload(b"<script>alert('hello')</script>", name, claim)
                self.assertEqual(record["kind"], "file")
                self.assertEqual(record["content_type"], "application/octet-stream")
        self.assertEqual(self.upload(b"text", "readme.txt", "text/html\r\nInjected: yes")["content_type"], "text/plain")
        self.assertEqual(self.upload(b"data", "archive.zip")["kind"], "archive")
        avif = b"\x00\x00\x00\x18ftypavif\x00\x00\x00\x00avifisom"
        self.assertEqual(self.upload(avif, "image.avif")["kind"], "file")

    def test_changed_bytes_are_rejected_even_with_same_size_and_mtime(self):
        record = self.upload(b"original")
        path = Path(self.store.get(record["attachment_id"])["path"])
        info = path.stat()
        path.write_bytes(b"modified")
        os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns))
        with self.assertRaisesRegex(ValueError, "attachment_integrity_mismatch"):
            self.store.resolve([record["attachment_id"]])

    def test_tampered_metadata_cannot_supply_a_path_or_new_checksum(self):
        record = self.upload(b"original")
        outside = Path(self.scratch.name) / "outside.txt"
        outside.write_bytes(b"secret")
        metadata = self.root / (record["attachment_id"] + ".json")
        forged = {**record, "path": str(outside), "sha256": hashlib.sha256(b"secret").hexdigest()}
        metadata.write_text(json.dumps(forged))
        with self.assertRaisesRegex(ValueError, "attachment_integrity_mismatch"):
            self.store.get(record["attachment_id"])
        self.assertTrue(self.store.remove(record["attachment_id"]))
        self.assertEqual(outside.read_bytes(), b"secret")

    def test_symlink_replacements_are_rejected_and_remove_unlinks_only_link(self):
        outside = Path(self.scratch.name) / "outside.txt"
        outside.write_bytes(b"secret")
        for suffix in (".bin", ".json"):
            with self.subTest(suffix=suffix):
                record = self.upload()
                path = self.root / (record["attachment_id"] + suffix)
                path.unlink()
                path.symlink_to(outside)
                with self.assertRaisesRegex(ValueError, "attachment_integrity_mismatch"):
                    self.store.get(record["attachment_id"])
                self.assertTrue(self.store.remove(record["attachment_id"]))
                self.assertEqual(outside.read_bytes(), b"secret")

    def test_hardlinked_and_replaced_blobs_are_rejected(self):
        for use_hardlink in (False, True):
            with self.subTest(use_hardlink=use_hardlink):
                record = self.upload(b"same bytes")
                path = self.root / (record["attachment_id"] + ".bin")
                path.unlink()
                outside = Path(self.scratch.name) / "replacement.txt"
                outside.write_bytes(b"same bytes")
                if use_hardlink:
                    os.link(outside, path)
                else:
                    path.write_bytes(b"same bytes")
                with self.assertRaisesRegex(ValueError, "attachment_integrity_mismatch"):
                    self.store.get(record["attachment_id"])

    def test_turn_count_and_total_bytes_are_bounded(self):
        ids = [self.upload(b"data")["attachment_id"] for _ in range(9)]
        self.assertEqual(len(self.store.resolve(ids[:8])), 8)
        with self.assertRaisesRegex(ValueError, "too_many_attachments"):
            self.store.resolve(ids)
        self.assertEqual(self.store.max_turn_bytes, 128 * 1024 * 1024)
        self.store.max_turn_bytes = 7
        with self.assertRaisesRegex(ValueError, "attachments_too_large"):
            self.store.resolve(ids[:2])
        self.assertEqual(self.store.resolve([]), [])
        with self.assertRaisesRegex(ValueError, "invalid_attachment_ids"):
            self.store.resolve({"attachment_id": ids[0]})

    def test_metadata_copies_and_new_sessions_cannot_override_trusted_records(self):
        public = self.upload()
        attachment_id = public["attachment_id"]
        public["size_bytes"] = 0
        trusted = self.store.get(attachment_id)
        trusted["sha256"] = "forged"
        self.assertEqual(self.store.get(attachment_id)["size_bytes"], 5)
        fresh = ChatUploadStore(self.root)
        with self.assertRaisesRegex(ValueError, "attachment_not_found"):
            fresh.get(attachment_id)
        self.assertFalse(fresh.remove(attachment_id))

    def test_remove_cleans_both_files_and_is_idempotent(self):
        attachment_id = self.upload()["attachment_id"]
        self.assertTrue(self.store.remove(attachment_id))
        self.assertFalse(self.store.remove(attachment_id))
        self.assertEqual(list(self.root.iterdir()), [])
        with self.assertRaisesRegex(ValueError, "attachment_not_found"):
            self.store.get(attachment_id)

    def test_symlink_root_and_replaced_directory_are_rejected(self):
        linked_root = Path(self.scratch.name) / "linked"
        linked_root.symlink_to(self.root, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "invalid_attachment_root"):
            ChatUploadStore(linked_root)
        record = self.upload()
        original_root = Path(self.scratch.name) / "original"
        self.root.rename(original_root)
        self.root.mkdir()
        with self.assertRaisesRegex(ValueError, "invalid_attachment_root"):
            self.store.get(record["attachment_id"])

    def test_concurrent_uploads_with_same_filename_keep_distinct_bytes(self):
        contents = [bytes([index]) * 10000 for index in range(8)]
        with ThreadPoolExecutor(max_workers=4) as executor:
            records = list(executor.map(self.upload, contents))
        self.assertEqual(len({record["attachment_id"] for record in records}), len(contents))
        for content, record in zip(contents, records):
            self.assertEqual(Path(self.store.get(record["attachment_id"])["path"]).read_bytes(), content)


if __name__ == "__main__":
    unittest.main()
