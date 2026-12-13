"""Compile the exact platform-neutral cache from the native panel, without AVFoundation."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


@unittest.skipUnless(shutil.which("swiftc"), "Swift compiler required")
class NativePreviewCacheTests(unittest.TestCase):
    def test_cache_identity_capacity_and_recency(self):
        panel = Path(__file__).resolve().parents[2] / "macOS/ZoeOS/ZoeOS/AnimationMonitorPanel.swift"
        source = panel.read_text()
        start = source.index("private struct AnimationPreviewKey: Hashable")
        end = source.index("private struct AnimationDecodedPreview", start)
        cache = source[start:end]
        smoke = r'''
func run() {
    var c = AnimationPreviewCache<String>(capacity: 2)
    let a = AnimationPreviewKey(digest: String(repeating: "a", count: 64), bytes: 10, format: "mp4")
    let b = AnimationPreviewKey(digest: String(repeating: "b", count: 64), bytes: 10, format: "mp4")
    let d = AnimationPreviewKey(digest: a.digest, bytes: 11, format: "mp4")
    let e = AnimationPreviewKey(digest: a.digest, bytes: 10, format: "webm")
    var n = 0
    func check(_ condition: @autoclosure () -> Bool) { precondition(condition()); n += 1 }
    check(c.value(for: a) == nil)
    c.insert("a", for: a)
    check(c.value(for: a) == "a")
    check(c.value(for: d) == nil)
    check(c.value(for: e) == nil)
    c.insert("b", for: b)
    check(c.value(for: a) == "a")
    c.insert("d", for: d)
    check(c.value(for: b) == nil)
    check(c.value(for: a) == "a")
    c.insert("updated", for: a)
    check(c.entries.count == 2)
    check(c.value(for: a) == "updated")
    c.clear()
    check(c.entries.isEmpty)
    check(c.value(for: a) == nil)
    check(AnimationPreviewCache<String>(capacity: 500).capacity == 8)
    check(AnimationPreviewCache<String>(capacity: 0).capacity == 1)
    print(n)
}
run()
'''
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            file = root / "main.swift"
            executable = root / "cache-test"
            file.write_text("import Foundation\n" + cache + smoke)
            subprocess.run(["swiftc", str(file), "-o", str(executable)], check=True,
                           capture_output=True, text=True, timeout=60)
            result = subprocess.run([str(executable)], check=True, capture_output=True,
                                    text=True, timeout=10)
            self.assertEqual(result.stdout.strip(), "13")


if __name__ == "__main__":
    unittest.main()
