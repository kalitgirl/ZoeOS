import Foundation
#if canImport(Darwin)
import Darwin
#elseif canImport(Glibc)
import Glibc
#endif

struct AnimationResourceSample: Decodable, Equatable, Sendable {
    let scope: String
    let rssBytes: Int64?
    let cpuTimeNS: Int64?
    let torchAllocatedBytes: Int64?

    enum CodingKeys: String, CodingKey {
        case scope
        case rssBytes = "rss_bytes"
        case cpuTimeNS = "cpu_time_ns"
        case torchAllocatedBytes = "torch_allocated_bytes"
    }

    var valid: Bool {
        scope == "worker_stage_boundary" &&
        [rssBytes, cpuTimeNS, torchAllocatedBytes].compactMap { $0 }.allSatisfy { $0 >= 0 }
    }
}

struct AnimationJobSnapshot: Decodable, Equatable, Sendable {
    let jobID: String
    let status: String
    let stage: String?
    let elapsedSecondsAtStage: Double?
    let totalElapsedSeconds: Double?
    let generationReady: Bool
    let backend: String?
    let precision: String?
    let gpuIndex: Int?
    let claimState: String?
    let batchState: String?
    let resources: AnimationResourceSample?
    let priority: Int?
    let attemptID: String?
    let cancellationRequested: Bool?

    enum CodingKeys: String, CodingKey {
        case jobID = "job_id", status, stage
        case elapsedSecondsAtStage = "elapsed_seconds_at_stage"
        case totalElapsedSeconds = "total_elapsed_seconds"
        case generationReady = "generation_ready"
        case backend, precision
        case gpuIndex = "gpu_index"
        case claimState = "claim_state"
        case batchState = "batch_state"
        case resources, priority
        case attemptID = "attempt_id"
        case cancellationRequested = "cancellation_requested"
    }
}

struct AnimationMonitorEnvelope: Decodable, Sendable {
    let schemaVersion: Int
    let scope: String
    let job: AnimationJobSnapshot

    enum CodingKeys: String, CodingKey {
        case schemaVersion = "schema_version", scope, job
    }

    static func decode(_ data: Data, expectedJobID: String) throws -> AnimationJobSnapshot {
        guard data.count <= 65536 else { throw AnimationMonitorError.invalidResponse }
        let envelope = try JSONDecoder().decode(Self.self, from: data)
        guard envelope.schemaVersion == 1, envelope.scope == "read_only_job_monitor",
              envelope.job.jobID == expectedJobID, !envelope.job.generationReady,
              envelope.job.resources?.valid != false,
              [envelope.job.elapsedSecondsAtStage, envelope.job.totalElapsedSeconds]
                .compactMap({ $0 }).allSatisfy({ $0.isFinite && $0 >= 0 }) else {
            throw AnimationMonitorError.invalidResponse
        }
        return envelope.job
    }
}

struct AnimationQueueEnvelope: Decodable, Sendable {
    let schemaVersion: Int
    let scope: String
    let jobs: [AnimationJobSnapshot]
    let truncated: Bool
    let generationReady: Bool

    enum CodingKeys: String, CodingKey {
        case schemaVersion = "schema_version", scope, jobs, truncated
        case generationReady = "generation_ready"
    }

    static func decode(_ data: Data, expectedScope: String = "read_only_queue_monitor") throws -> Self {
        guard data.count <= 65536 else { throw AnimationMonitorError.invalidResponse }
        let envelope = try JSONDecoder().decode(Self.self, from: data)
        guard envelope.schemaVersion == 1, envelope.scope == expectedScope,
              !envelope.generationReady, envelope.jobs.count <= 100,
              Set(envelope.jobs.map(\.jobID)).count == envelope.jobs.count,
              envelope.jobs.allSatisfy({ job in
                  AnimationMonitorClient.validJobID(job.jobID) && !job.generationReady &&
                  job.resources?.valid != false &&
                  (job.priority.map { (-100...100).contains($0) } ?? (expectedScope != "owned_queue_monitor")) &&
                  (job.attemptID.map { $0.range(of: "^[a-f0-9]{32}$", options: .regularExpression) != nil } ?? true) &&
                  (expectedScope != "owned_queue_monitor" || job.cancellationRequested != nil) &&
                  (job.cancellationRequested != true || job.attemptID != nil) &&
                  [job.elapsedSecondsAtStage, job.totalElapsedSeconds].compactMap({ $0 }).allSatisfy({ $0.isFinite && $0 >= 0 }) &&
                  ["cpu", "cuda", "rocm", "mps"].contains(job.backend ?? "") &&
                  ["fp32", "fp16", "bf16"].contains(job.precision ?? "") &&
                  (job.gpuIndex.map { (0...65535).contains($0) && ["cuda", "rocm"].contains(job.backend ?? "") } ?? true)
              }) else { throw AnimationMonitorError.invalidResponse }
        return envelope
    }
}

enum AnimationMonitorError: LocalizedError {
    case invalidSelection, invalidResponse, unavailable, timedOut
    var errorDescription: String? {
        switch self {
        case .invalidSelection: return "Select a local journal directory and a valid job ID."
        case .invalidResponse: return "The monitor returned an invalid response."
        case .unavailable: return "The local animation monitor is unavailable."
        case .timedOut: return "The animation monitor did not respond in time."
        }
    }
}

enum AnimationMonitorClient {
    static func validJobID(_ value: String) -> Bool {
        (1...80).contains(value.utf8.count) && value.utf8.allSatisfy {
            (65...90).contains($0) || (97...122).contains($0) || (48...57).contains($0) || $0 == 45 || $0 == 95
        }
    }

    static func snapshot(repository: URL, journal: URL, jobID: String) async throws -> AnimationJobSnapshot {
        guard validJobID(jobID), journal.isFileURL, journal.path.hasPrefix("/") else {
            throw AnimationMonitorError.invalidSelection
        }
        let data = try await read(repository: repository, journal: journal, arguments: ["--job-id", jobID])
        return try AnimationMonitorEnvelope.decode(data, expectedJobID: jobID)
    }

    static func queueSnapshot(repository: URL, journal: URL) async throws -> AnimationQueueEnvelope {
        guard journal.isFileURL, journal.path.hasPrefix("/") else { throw AnimationMonitorError.invalidSelection }
        return try AnimationQueueEnvelope.decode(await read(repository: repository, journal: journal, arguments: ["--queue"]))
    }

    static func exportVideo(repository: URL, video: AnimationVerifiedVideo, destination: URL, approved: Bool) async throws -> AnimationExportReceipt {
        guard approved, video.valid, video.scope == "verified_playback_snapshot", video.leaseID != nil,
              destination.isFileURL, destination.path.hasPrefix("/"), destination.pathExtension.lowercased() == video.format else {
            throw AnimationMonitorError.invalidSelection
        }
        let source = try video.localURL()
        let journal = source.deletingLastPathComponent().deletingLastPathComponent()
        // Foundation can shorten /private/var to /var on macOS, whereas
        // Python Path.resolve() returns the POSIX canonical spelling.
        // Canonicalise only the existing parent; never follow the final filename.
        let parent = destination.deletingLastPathComponent().path
        guard let resolved = parent.withCString({ realpath($0, nil) }) else {
            throw AnimationMonitorError.invalidSelection
        }
        defer { free(resolved) }
        let canonicalParent = String(cString: resolved)
        let expected = (canonicalParent == "/" ? "" : canonicalParent) + "/" + destination.lastPathComponent
        let data = try await read(repository: repository, journal: journal, arguments: ["--job-id", video.jobID,
            "--destination", expected, "--expected-sha256", video.artifactSHA256, "--approved"], exporting: true)
        let receipt = try JSONDecoder().decode(AnimationExportReceipt.self, from: data)
        guard receipt.scope == "verified_video_export", receipt.jobID == video.jobID, receipt.path == expected,
              receipt.artifactSHA256 == video.artifactSHA256, receipt.artifactBytes == video.artifactBytes,
              !receipt.originalModified, !receipt.generationReady else { throw AnimationMonitorError.invalidResponse }
        return receipt
    }

    private static func read(repository: URL, journal: URL, arguments: [String], exporting: Bool = false) async throws -> Data {
        // One owned subprocess, one bounded nonblocking pipe, and one deadline.
        let operation = Task.detached(priority: .utility) { () throws -> Data in
            try Task.checkCancellation()
            let process = Process()
            process.executableURL = URL(fileURLWithPath: "/usr/bin/env")
            // Swift's subprocess may inherit a blocked SIGTERM (notably on Linux).
            // Restore normal termination before importing any monitor modules.
            let module = exporting ? "Zoeanimation.export_cli" : "Zoeanimation.monitor_cli"
            let launcher = "import signal,runpy;signal.signal(signal.SIGTERM,signal.SIG_DFL);signal.pthread_sigmask(signal.SIG_UNBLOCK,{signal.SIGTERM});runpy.run_module('\(module)',run_name='__main__')"
            process.arguments = ["python3", "-B", "-c", launcher, "--journal-root", journal.path] + arguments
            process.currentDirectoryURL = repository
            let output = Pipe()
            process.standardOutput = output
            process.standardError = FileHandle.nullDevice
            process.standardInput = FileHandle.nullDevice
            let reader = output.fileHandleForReading
            let fd = reader.fileDescriptor
            defer {
                if process.isRunning { process.terminate() }
                try? output.fileHandleForWriting.close()
                try? reader.close()
            }
            let flags = fcntl(fd, F_GETFL)
            guard flags >= 0, fcntl(fd, F_SETFL, flags | O_NONBLOCK) == 0 else {
                throw AnimationMonitorError.unavailable
            }
            let clock = ContinuousClock()
            let deadline = clock.now.advanced(by: .seconds(exporting ? 300 : 8))
            do { try process.run() } catch { throw AnimationMonitorError.unavailable }
            try? output.fileHandleForWriting.close()
            var data = Data()
            var bytes = [UInt8](repeating: 0, count: 4096)
            var eof = false
            while true {
                try Task.checkCancellation()
                guard clock.now < deadline else { throw AnimationMonitorError.timedOut }
                if !eof {
                    let count = bytes.withUnsafeMutableBytes { buffer in
                        #if canImport(Darwin)
                        Darwin.read(fd, buffer.baseAddress!, buffer.count)
                        #else
                        Glibc.read(fd, buffer.baseAddress!, buffer.count)
                        #endif
                    }
                    if count > 0 {
                        guard data.count + count <= 65536 else { throw AnimationMonitorError.invalidResponse }
                        data.append(contentsOf: bytes.prefix(count))
                        continue
                    } else if count == 0 {
                        eof = true
                    } else if errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR {
                        throw AnimationMonitorError.unavailable
                    }
                }
                if eof && !process.isRunning {
                    guard process.terminationStatus == 0 else { throw AnimationMonitorError.unavailable }
                    return data
                }
                try await Task.sleep(for: .milliseconds(50))
            }
        }
        return try await withTaskCancellationHandler(operation: {
            try await operation.value
        }, onCancel: {
            operation.cancel()
        })
    }
}

struct AnimationExportReceipt: Decodable, Sendable {
    let scope: String
    let jobID: String
    let path: String
    let artifactSHA256: String
    let artifactBytes: Int64
    let originalModified: Bool
    let generationReady: Bool
    enum CodingKeys: String, CodingKey {
        case scope, jobID = "job_id", path, artifactSHA256 = "artifact_sha256", artifactBytes = "artifact_bytes"
        case originalModified = "original_modified", generationReady = "generation_ready"
    }
}
