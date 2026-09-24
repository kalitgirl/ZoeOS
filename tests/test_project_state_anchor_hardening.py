"""Adversarial regressions for the current project-state scanner."""
import copy
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zoeos_integration import project_state_anchor as anchor


class AnchorHardeningTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.artifact = self.root / 'stable.json'
        self.checksum = self.root / 'SHA256SUMS.txt'
        self.set_release('1.0')

    def set_release(self, version):
        data = json.dumps({'schema': 'zoeos.stable-step.v1', 'version': version,
                           'repository': 'kalitgirl/ZoeOS'}).encode()
        self.artifact.write_bytes(data)
        self.checksum.write_text(hashlib.sha256(data).hexdigest() + '  stable.json\n')

    def snap(self, **kw):
        return anchor.snapshot_project_state(self.root, stable_artifact='stable.json',
            stable_checksum='SHA256SUMS.txt', current_repository_commit_sha='a' * 40, **kw)

    def test_invalid_snapshot_identity(self):
        original = self.snap()
        for field in ('stable_version', 'stable_artifact_sha256', 'current_repository_commit_sha',
                      'stable_artifact', 'stable_checksum'):
            for value in (None, 42, ''):
                with self.subTest(field=field, value=value):
                    bad = copy.deepcopy(original)
                    bad[field] = value
                    bad['fingerprint_sha256'] = anchor._fingerprint(anchor._without_fingerprint(bad))
                    with self.assertRaises(anchor.ProjectStateAnchorError):
                        anchor.diff_project_states(bad, bad)

    def test_windows_and_numeric_paths(self):
        for path in ('C:/outside.json', 'C:outside.json', '..\\outside', '\\\\host\\share', 1):
            with self.subTest(path=path), self.assertRaises(anchor.ProjectStateAnchorError):
                anchor._safe_relative(path, 'test')

    def test_worktree_metadata(self):
        before = self.snap()
        (self.root / '.git').write_text('gitdir: /some/other/worktree')
        self.assertEqual(before, self.snap())

    def test_sparse_file_rejected_before_open(self):
        with (self.root / 'large').open('wb') as stream:
            stream.truncate(1_000_000_000)
        original = os.open
        def bounded(path, *args, **kwargs):
            self.assertNotEqual(path, 'large')
            return original(path, *args, **kwargs)
        with patch.object(anchor.os, 'open', bounded), patch.object(anchor.os, 'supports_dir_fd', {bounded}):
            with self.assertRaisesRegex(anchor.ProjectStateAnchorError, 'total_bytes_limit'):
                self.snap(max_total_bytes=1024)

    def test_deep_tree_bounded(self):
        paths, directory = [], self.root
        for _ in range(260):
            directory = directory / 'd'
            directory.mkdir()
            paths.append(directory)
        try:
            with self.assertRaisesRegex(anchor.ProjectStateAnchorError, 'depth_limit'):
                self.snap()
        finally:
            for directory in reversed(paths):
                directory.rmdir()

    def test_directory_enumeration_bounded(self):
        for i in range(280):
            (self.root / str(i)).mkdir()
        with self.assertRaisesRegex(anchor.ProjectStateAnchorError, 'entry_limit|file_limit'):
            self.snap(max_files=2)

    def test_non_utf8_filename(self):
        if os.name != 'posix':
            self.skipTest('POSIX byte filename')
        name = os.fsdecode(b'file-\xff')
        try:
            (self.root / name).write_text('content')
        except OSError as exc:
            if exc.errno == 92:  # APFS rejects invalid UTF-8 names.
                self.assertEqual(json.loads(anchor._canonical({'path': name})), {'path': name})
                self.skipTest('Filesystem rejects non-UTF8 names; serialization checked')
            raise
        snap = self.snap()
        self.assertIn(name, [item['path'] for item in snap['files']])
        self.assertEqual(json.loads(anchor._canonical(snap)), snap)
        anchor.diff_project_states(snap, snap)

    def test_stable_change_during_scan(self):
        original = anchor._scan
        def mutate(*args):
            self.set_release('2.0')
            return original(*args)
        with patch.object(anchor, '_scan', mutate), self.assertRaisesRegex(anchor.ProjectStateAnchorError, 'stable_binding_changed'):
            self.snap()

    def test_symlink_replacement_during_open(self):
        target = self.root / 'victim'
        target.write_text('original')
        original = os.open
        def replace(path, *args, **kwargs):
            if path == 'victim':
                target.unlink()
                target.symlink_to(self.artifact)
            return original(path, *args, **kwargs)
        with patch.object(anchor.os, 'open', replace), patch.object(anchor.os, 'supports_dir_fd', {replace}):
            with self.assertRaisesRegex(anchor.ProjectStateAnchorError, 'unreadable_or_changed'):
                self.snap()

    def test_control_file_size_bounded(self):
        with self.artifact.open('wb') as stream:
            stream.truncate(2_000_000)
        with self.assertRaisesRegex(anchor.ProjectStateAnchorError, 'too_large'):
            self.snap()

    @unittest.skipUnless(hasattr(os, 'mkfifo'), 'POSIX special files required')
    def test_ignored_names_cannot_hide_special_files(self):
        for name in ('.DS_Store', '.git'):
            with self.subTest(name=name):
                path = self.root / name
                os.mkfifo(path)
                try:
                    with self.assertRaisesRegex(anchor.ProjectStateAnchorError, 'nonregular_path'):
                        self.snap()
                finally:
                    path.unlink()

    def test_ignored_file_name_directory_is_scanned(self):
        directory = self.root / '.DS_Store'
        directory.mkdir()
        (directory / 'source.py').write_text('value = 1\n')
        self.assertIn('.DS_Store/source.py', [row['path'] for row in self.snap()['files']])

    def test_ignored_file_name_symlink_is_rejected(self):
        for name in ('.DS_Store', '.git'):
            with self.subTest(name=name):
                link = self.root / name
                link.symlink_to(self.artifact)
                try:
                    with self.assertRaisesRegex(anchor.ProjectStateAnchorError, 'symlink_rejected'):
                        self.snap()
                finally:
                    link.unlink()

    def test_checksum_record_uses_exact_filename_and_mode_marker(self):
        digest = hashlib.sha256(self.artifact.read_bytes()).hexdigest()
        for suffix in ('  stable.json', ' *stable.json'):
            with self.subTest(valid=suffix):
                self.checksum.write_text(digest + suffix + '\n')
                self.assertEqual(self.snap()['stable_artifact_sha256'], digest)
        for suffix in ('  unrelated stable.json', ' **stable.json',
                       '  *stable.json', '\tstable.json', ' stable.json'):
            with self.subTest(invalid=suffix):
                self.checksum.write_text(digest + suffix + '\n')
                with self.assertRaisesRegex(anchor.ProjectStateAnchorError, 'checksum_entry'):
                    self.snap()
