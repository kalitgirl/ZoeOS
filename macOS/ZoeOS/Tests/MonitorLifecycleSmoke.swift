import Foundation
#if canImport(Darwin)
import Darwin
#elseif canImport(Glibc)
import Glibc
#endif

@main struct MonitorLifecycleSmoke {
    static func main() async throws {
        let root = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
        let repository = root.appendingPathComponent("fixture")
        let module = repository.appendingPathComponent("Zoeanimation")
        try FileManager.default.createDirectory(at: module, withIntermediateDirectories: true)
        let script = module.appendingPathComponent("monitor_cli.py")
        let marker = repository.appendingPathComponent("started")
        try "import os,time\nfrom pathlib import Path\nPath('started').write_text(str(os.getpid()))\ntime.sleep(30)\n".write(to: script, atomically: true, encoding: .utf8)
        let operation = Task { try await AnimationMonitorClient.queueSnapshot(repository: repository, journal: root) }
        let clock = ContinuousClock()
        let deadline = clock.now.advanced(by: .seconds(4))
        while !FileManager.default.fileExists(atPath: marker.path) && clock.now < deadline {
            try await Task.sleep(for: .milliseconds(50))
        }
        let pid = Int32(try String(contentsOf: marker, encoding: .utf8))!
        let start = clock.now
        operation.cancel()
        do { _ = try await operation.value; fatalError("cancelled monitor returned data") }
        catch is CancellationError { }
        precondition(clock.now - start < .seconds(2))
        let exitDeadline = clock.now.advanced(by: .seconds(3))
        while kill(pid, 0) == 0 && clock.now < exitDeadline {
            try await Task.sleep(for: .milliseconds(50))
        }
        precondition(kill(pid, 0) != 0, "monitor child not stopped")
        try "print('x' * 1000000)\n".write(to: script, atomically: true, encoding: .utf8)
        do { _ = try await AnimationMonitorClient.queueSnapshot(repository: repository, journal: root); fatalError("oversize accepted") }
        catch AnimationMonitorError.invalidResponse { }
        try "import time\ntime.sleep(30)\n".write(to: script, atomically: true, encoding: .utf8)
        let timeoutStart = clock.now
        do { _ = try await AnimationMonitorClient.queueSnapshot(repository: repository, journal: root); fatalError("timeout accepted") }
        catch AnimationMonitorError.timedOut { }
        precondition(clock.now - timeoutStart < .seconds(10))
        print("PASS: cancellation, child exit, output bound and timeout")
    }
}
