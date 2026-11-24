import Foundation
import Darwin

/// Standalone macOS client; calls are serialized and blocking on this actor,
/// not on the SwiftUI main actor. Integrate into the app target after review.
actor PlanningBridgeClient {
    enum BridgeError: Error {
        case stopped, invalidResponse, responseTooLarge, timeout, commandTooLarge, ioFailure
    }

    private let process = Process()
    private let input = Pipe()
    private let output = Pipe()
    private var pending = Data()

    init(python: URL, repository: URL, database: URL? = nil) throws {
        process.executableURL = python
        process.currentDirectoryURL = repository
        process.arguments = ["-u", "-m", "Zoeanimation.adapters.ltx2.bridge"]
        if let database = database {
            process.arguments = (process.arguments ?? []) + ["--database", database.path]
        }
        process.standardInput = input
        process.standardOutput = output
        process.standardError = FileHandle.standardError
        try process.run()
    }

    func isHealthy() -> Bool { process.isRunning }

    // A timed-out request has an unknown outcome. Never replay it automatically.
    func send(_ command: Command, timeout: TimeInterval = 10) throws -> Response {
        guard timeout.isFinite, timeout > 0, timeout <= 300 else {
            throw BridgeError.timeout
        }
        let deadline = ProcessInfo.processInfo.systemUptime + timeout
        guard process.isRunning else { throw BridgeError.stopped }
        var data = try JSONEncoder().encode(command)
        guard data.count < 4096 else { throw BridgeError.commandTooLarge }
        data.append(10)
        do {
        try input.fileHandleForWriting.write(contentsOf: data)
        while true {
            if let newline = pending.firstIndex(of: 10) {
                guard pending.distance(from: pending.startIndex, to: newline) <= 1_048_576 else { throw BridgeError.responseTooLarge }
                let line = Data(pending[..<newline])
                pending.removeSubrange(...newline)
                let response = try JSONDecoder().decode(Response.self, from: line)
                guard response.version == 1 else { throw BridgeError.invalidResponse }
                return response
            }
            guard pending.count < 1_048_576 else {
                process.terminate()
                throw BridgeError.responseTooLarge
            }
            let remaining = deadline - ProcessInfo.processInfo.systemUptime
            guard remaining > 0 else { throw BridgeError.timeout }
            var descriptor = pollfd(fd: output.fileHandleForReading.fileDescriptor,
                                    events: Int16(POLLIN), revents: 0)
            let ready = Darwin.poll(&descriptor, 1, Int32(ceil(remaining * 1000)))
            if ready == 0 { throw BridgeError.timeout }
            if ready < 0 {
                if errno == EINTR { continue }
                throw BridgeError.ioFailure
            }
            let chunk = output.fileHandleForReading.availableData
            guard !chunk.isEmpty else { throw BridgeError.stopped }
            pending.append(chunk)
        }
        } catch {
            stop()
            throw error
        }
    }

    func stop() {
        try? input.fileHandleForWriting.close()
        if process.isRunning { process.terminate() }
    }

    struct Command: Encodable, Sendable {
        let version = 1
        let command: String
        var job_id: String? = nil
        var request: Request? = nil
    }

    struct Request: Encodable, Sendable {
        let prompt: String
        var task = "text_to_video"
        var image_reference: String? = nil
        var character_reference: String? = nil
        var rig_reference: String? = nil
        var audio_reference: String? = nil
        var camera_motion = ""
        var body_motion = ""
        var width = 768
        var height = 512
        var fps = 24
        var duration_seconds = 5.0
    }

    struct Response: Decodable, Sendable {
        let version: Int
        let ok: Bool
        let job: Job?
        let jobs: [Job]?
        let events: [Event]?
        let error: String?
    }

    struct Job: Decodable, Sendable {
        let id: String
        let state: String
        let error: String?
    }

    struct Event: Decodable, Sendable {
        let sequence: Int
        let job_id: String
        let state: String
        let timestamp: String
        let planning_percent: Int?
        let rendering_percent: Int?
        let eta_seconds: Double?
        let schema_version: Int
    }
}
