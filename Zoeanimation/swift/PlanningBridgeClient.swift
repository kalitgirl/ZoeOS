import Foundation

/// Standalone macOS client; calls are serialized and blocking on this actor,
/// not on the SwiftUI main actor. Integrate into the app target after review.
actor PlanningBridgeClient {
    enum BridgeError: Error {
        case stopped, invalidResponse, responseTooLarge
    }

    private let process = Process()
    private let input = Pipe()
    private let output = Pipe()
    private var pending = Data()

    init(python: URL, repository: URL) throws {
        process.executableURL = python
        process.currentDirectoryURL = repository
        process.arguments = ["-u", "-m", "Zoeanimation.adapters.ltx2.bridge"]
        process.standardInput = input
        process.standardOutput = output
        process.standardError = FileHandle.standardError
        try process.run()
    }

    func send(_ command: Command) throws -> Response {
        guard process.isRunning else { throw BridgeError.stopped }
        var data = try JSONEncoder().encode(command)
        data.append(10)
        try input.fileHandleForWriting.write(contentsOf: data)
        while true {
            if let newline = pending.firstIndex(of: 10) {
                let line = Data(pending[..<newline])
                pending.removeSubrange(...newline)
                return try JSONDecoder().decode(Response.self, from: line)
            }
            guard pending.count < 1_048_576 else {
                process.terminate()
                throw BridgeError.responseTooLarge
            }
            let chunk = output.fileHandleForReading.availableData
            guard !chunk.isEmpty else { throw BridgeError.stopped }
            pending.append(chunk)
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
