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

    def test_memory_pressure_cache_limits(self):
        panel = Path(__file__).resolve().parents[2] / "macOS/ZoeOS/ZoeOS/AnimationMonitorPanel.swift"
        source = panel.read_text()
        start = source.index("private struct AnimationPreviewKey: Hashable")
        end = source.index("private struct AnimationDecodedPreview", start)
        cache = source[start:end]
        smoke = r'''
private func run() {
    var cache = AnimationPreviewCache<Int>()
    let keys = (0..<9).map { AnimationPreviewKey(digest: String($0), bytes: 1, format: "mp4") }
    var checks = 0
    func check(_ condition: @autoclosure () -> Bool) { precondition(condition()); checks += 1 }
    for i in 0..<8 { cache.insert(i, for: keys[i]) }
    check(cache.entries.count == 8)
    check(cache.value(for: keys[0]) == 0)
    cache.setActiveCapacity(2)
    check(cache.activeCapacity == 2)
    check(cache.entries.count == 2)
    check(cache.value(for: keys[0]) == 0)
    check(cache.value(for: keys[7]) == 7)
    check(cache.value(for: keys[1]) == nil)
    cache.setActiveCapacity(0)
    check(cache.entries.isEmpty)
    cache.insert(8, for: keys[8])
    check(cache.entries.isEmpty)
    cache.setActiveCapacity(99)
    check(cache.activeCapacity == 8)
    cache.insert(8, for: keys[8])
    check(cache.value(for: keys[8]) == 8)
    cache.setActiveCapacity(-1)
    check(cache.activeCapacity == 0)
    check(cache.entries.isEmpty)
    print(checks)
}
run()
'''
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            file = root / "main.swift"
            executable = root / "pressure-test"
            file.write_text("import Foundation\n" + cache + smoke)
            subprocess.run(["swiftc", str(file), "-o", str(executable)], check=True,
                           capture_output=True, text=True, timeout=60)
            result = subprocess.run([str(executable)], check=True, capture_output=True,
                                    text=True, timeout=10)
            self.assertEqual(result.stdout.strip(), "13")

    def test_cancel_join_precedes_release(self):
        panel = Path(__file__).resolve().parents[2] / "macOS/ZoeOS/ZoeOS/AnimationMonitorPanel.swift"
        source = panel.read_text()
        start = source.index("@MainActor\nprivate func joinCancelledPreview(")
        end = source.index("private struct AnimationHistoryPanel", start)
        helper = source[start:end]
        smoke = r'''
@MainActor
private func run() async {
    var checks = 0
    for _ in 0..<20 {
        var events: [String] = []
        let pending = Task { @MainActor in
            while !Task.isCancelled { await Task.yield() }
            events.append("cancel observed")
            // A cancelled task can still have asynchronous cleanup to perform.
            for _ in 0..<5 { await Task.yield() }
            events.append("decoder finished")
        }
        await joinCancelledPreview(pending) { events.append("cancel decoder") }
        events.append("release allowed")
        precondition(events == ["cancel decoder", "cancel observed", "decoder finished", "release allowed"])
        checks += 1
    }
    var nilCancelled = false
    await joinCancelledPreview(nil) { nilCancelled = true }
    precondition(nilCancelled)
    checks += 1
    let alreadyFinished = Task { @MainActor in }
    await alreadyFinished.value
    var finishedCancelled = false
    await joinCancelledPreview(alreadyFinished) { finishedCancelled = true }
    precondition(finishedCancelled)
    checks += 1
    print(checks)
}
await run()
'''
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            file = root / "main.swift"
            executable = root / "lifecycle-test"
            file.write_text("import Foundation\n" + helper + smoke)
            subprocess.run(["swiftc", str(file), "-o", str(executable)], check=True,
                           capture_output=True, text=True, timeout=60)
            result = subprocess.run([str(executable)], check=True, capture_output=True,
                                    text=True, timeout=10)
            self.assertEqual(result.stdout.strip(), "22")
        stop = source[source.index("    @MainActor private func stopPlayback()"):
                      source.index("    @MainActor private func viewVideo(")]
        self.assertLess(stop.index("await joinCancelledPreview"), stop.index(".releasePlayback("))
        self.assertIn("previewGenerator?.cancelAllCGImageGeneration()", source)
        self.assertIn("previewAsset?.cancelLoading()", source)

    def test_save_session_rejects_stale_modal_approval(self):
        panel = Path(__file__).resolve().parents[2] / "macOS/ZoeOS/ZoeOS/AnimationMonitorPanel.swift"
        source = panel.read_text()
        start = source.index("private func animationSaveSessionIsCurrent(")
        end = source.index("private struct AnimationHistoryPanel", start)
        helper = source[start:end]
        smoke = r'''
let epoch = UUID()
let different = UUID()
func allowed(_ lease: String?, _ current: UUID, _ visible: Bool = true,
             _ uncertain: Bool = false, _ cancelled: Bool = false) -> Bool {
    animationSaveSessionIsCurrent(lease: "first", currentLease: lease,
        epoch: epoch, currentEpoch: current, visible: visible,
        uncertain: uncertain, cancelled: cancelled)
}
precondition(allowed("first", epoch))
precondition(!allowed(nil, epoch))
precondition(!allowed("other", epoch))
precondition(!allowed("first", different))
precondition(!allowed("first", epoch, false))
precondition(!allowed("first", epoch, true, true))
precondition(!allowed("first", epoch, true, false, true))
print("7")
'''
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            file = root / "main.swift"
            executable = root / "save-session-test"
            file.write_text("import Foundation\n" + helper + smoke)
            subprocess.run(["swiftc", str(file), "-o", str(executable)], check=True,
                           capture_output=True, text=True, timeout=60)
            result = subprocess.run([str(executable)], check=True, capture_output=True,
                                    text=True, timeout=10)
            self.assertEqual(result.stdout.strip(), "7")
        save = source[source.index("    @MainActor private func saveVideo("):
                      source.index("    @MainActor private func stopPlayback()")]
        self.assertLess(save.index("busy = true"), save.index("panel.runModal()"))
        self.assertLess(save.index("panel.runModal()"), save.index("animationSaveSessionIsCurrent("))
        self.assertLess(save.index("animationSaveSessionIsCurrent("), save.index("AnimationMonitorClient.exportVideo("))


if __name__ == "__main__":
    unittest.main()
