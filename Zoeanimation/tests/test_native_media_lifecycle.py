"""Run the production Swift clients against the real owner transport on macOS."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from Zoeanimation import job_journal
from Zoeanimation.job_control import JobControlSession
from Zoeanimation.tests import test_control_http, test_generation_claim


@unittest.skipUnless(sys.platform == 'darwin' and shutil.which('swiftc') and shutil.which('ffmpeg')
                     and shutil.which('ffprobe'), 'macOS Swift and FFmpeg required')
class NativeMediaLifecycleTests(unittest.TestCase):
    setUp = test_generation_claim.QueueClaimTests.setUp
    start = test_control_http.ControlHTTPTests.start

    def test_native_media_lifecycle(self):
        repository = Path(__file__).resolve().parents[2]
        fixture = self.root / 'native-fixture.mp4'
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=size=64x64:rate=24',
                        '-frames:v','48','-c:v','libx264','-pix_fmt','yuv420p',str(fixture)],
                       check=True, timeout=30)
        data = fixture.read_bytes()
        output = self.root / 'first.mp4'
        def run(request, path, *, _journal_event, **kwargs):
            path.write_bytes(data)
            _journal_event('prepared', self.root / '.zoe-animation-fixture', {
                'scope':'executor_wall_time_and_artifact','generation_ready':False,
                'artifact_bytes':len(data),'artifact_sha256':hashlib.sha256(data).hexdigest()})
            return {'status':'completed'}
        with patch.object(job_journal,'run_isolated',side_effect=run):
            job_journal.run_recoverable(None,output,journal_root=self.root,job_id='first')
        # Only this isolated owner transport uses the synthetic token.
        with patch.object(test_control_http.GateFixture, 'token', 'A'*43):
            self.start(JobControlSession(self.queue))
            with tempfile.TemporaryDirectory() as outside:
                root = Path(outside).resolve()
                executable = root/'native-smoke'
                swift = repository/'macOS/ZoeOS'
                subprocess.run(['swiftc',str(swift/'ZoeOS/AnimationMonitorClient.swift'),
                    str(swift/'ZoeOS/AnimationControlClient.swift'),
                    str(swift/'Tests/NativeMediaLifecycleSmoke.swift'),'-o',str(executable)],
                    check=True,timeout=120)
                result = subprocess.run([str(executable),
                    f'http://127.0.0.1:{self.server.server_port}/session/{"A"*43}',
                    str(repository),str(root/'export.mp4')],check=False,
                    capture_output=True,text=True,timeout=60)
                print(result.stdout, end='')
                self.assertEqual(result.returncode,0,result.stderr)
                self.assertEqual(sum(line.startswith('PASS ') for line in result.stdout.splitlines()),8)
                self.assertEqual((root/'export.mp4').read_bytes(),data)
        self.assertEqual(output.read_bytes(), data)


if __name__ == '__main__':
    unittest.main()
