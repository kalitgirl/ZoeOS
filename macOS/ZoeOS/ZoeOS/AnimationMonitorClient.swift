import Foundation

struct AnimationJobSnapshot: Decodable, Equatable, Sendable {
    let jobID: String
    let status: String
    let stage: String?
    let elapsedSecondsAtStage: Double?
    let totalElapsedSeconds: Double?
    let generationReady: Bool

    enum CodingKeys: String, CodingKey {
        case jobID = "job_id", status, stage
        case elapsedSecondsAtStage = "elapsed_seconds_at_stage"
        case totalElapsedSeconds = "total_elapsed_seconds"
        case generationReady = "generation_ready"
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
              [envelope.job.elapsedSecondsAtStage, envelope.job.totalElapsedSeconds]
                .compactMap({ $0 }).allSatisfy({ $0.isFinite && $0 >= 0 }) else {
            throw AnimationMonitorError.invalidResponse
        }
        return envelope.job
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
        // A background process only reads the selected journal. Never pass through shell text.
        return try await Task.detached(priority: .utility) {
            let process = Process()
            process.executableURL = URL(fileURLWithPath: "/usr/bin/env")
            process.arguments = ["python3", "-m", "Zoeanimation.monitor_cli", "--journal-root", journal.path, "--job-id", jobID]
            process.currentDirectoryURL = repository
            let output = Pipe()
            process.standardOutput = output
            process.standardError = FileHandle.nullDevice
            process.standardInput = FileHandle.nullDevice
            let completed = DispatchSemaphore(value: 0)
            process.terminationHandler = { _ in completed.signal() }
            // The Python contract produces one small JSON object. Drain concurrently so
            // a pipe buffer cannot deadlock the monitor process.
            let reader = output.fileHandleForReading
            let readTask = Task.detached(priority: .utility) { () -> Data in
                var data = Data()
                while let bytes = try? reader.read(upToCount: 4096), !bytes.isEmpty {
                    if data.count + bytes.count > 65536 { return Data() }
                    data.append(bytes)
                }
                return data
            }
            do { try process.run() } catch {
                try? output.fileHandleForWriting.close()
                throw AnimationMonitorError.unavailable
            }
            try? output.fileHandleForWriting.close()
            if completed.wait(timeout: .now() + 8) == .timedOut {
                if process.isRunning { process.terminate() }
                throw AnimationMonitorError.timedOut
            }
            guard process.terminationStatus == 0 else { throw AnimationMonitorError.unavailable }
            let data = await readTask.value
            return try AnimationMonitorEnvelope.decode(data, expectedJobID: jobID)
        }.value
    }
}
