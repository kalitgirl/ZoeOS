import Foundation
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif

struct AnimationControlAttempt: Decodable, Sendable {
    let jobID: String
    let attemptID: String
    let cancellationRequested: Bool
    enum CodingKeys: String, CodingKey {
        case jobID = "job_id", attemptID = "attempt_id", cancellationRequested = "cancellation_requested"
    }
}

enum AnimationControlCommand: Sendable {
    case inspect
    case queue
    case profiles
    case cancel(jobID: String, attemptID: String)
    case priority(jobID: String, expected: Int, new: Int)

    fileprivate var body: [String: Any] {
        get throws {
            switch self {
            case .inspect: return ["action": "inspect"]
            case .queue: return ["action": "queue"]
            case .profiles: return ["action": "profiles"]
            case let .cancel(jobID, attemptID):
                guard AnimationMonitorClient.validJobID(jobID), attemptID.range(of: "^[a-f0-9]{32}$", options: .regularExpression) != nil else {
                    throw AnimationMonitorError.invalidSelection
                }
                return ["action": "cancel", "job_id": jobID, "attempt_id": attemptID, "approved": true]
            case let .priority(jobID, expected, new):
                guard AnimationMonitorClient.validJobID(jobID), (-100...100).contains(expected), (-100...100).contains(new) else {
                    throw AnimationMonitorError.invalidSelection
                }
                return ["action": "priority", "job_id": jobID, "expected_priority": expected, "new_priority": new, "approved": true]
            }
        }
    }
}

private final class NoControlRedirect: NSObject, URLSessionTaskDelegate, @unchecked Sendable {
    func urlSession(_ session: URLSession, task: URLSessionTask,
                    willPerformHTTPRedirection response: HTTPURLResponse, newRequest request: URLRequest,
                    completionHandler: @escaping (URLRequest?) -> Void) {
        completionHandler(nil)
    }
}

struct AnimationControlClient: Sendable {
    private let endpoint: URL
    private let token: String

    init(ownerURL: URL) throws {
        guard var parts = URLComponents(url: ownerURL, resolvingAgainstBaseURL: false),
              parts.scheme == "http", parts.host == "127.0.0.1", let port = parts.port,
              (1...65535).contains(port), parts.user == nil, parts.password == nil,
              parts.query == nil, parts.fragment == nil,
              parts.percentEncodedPath.range(of: "^/session/[A-Za-z0-9_-]{43}$", options: .regularExpression) != nil else {
            throw AnimationMonitorError.invalidSelection
        }
        token = String(parts.percentEncodedPath.dropFirst("/session/".count))
        parts.path = "/api/animation/jobs/control"
        guard let url = parts.url else { throw AnimationMonitorError.invalidSelection }
        endpoint = url
    }

    func ownedQueue() async throws -> AnimationQueueEnvelope {
        try AnimationQueueEnvelope.decode(await send(.queue), expectedScope: "owned_queue_monitor")
    }

    func profiles() async throws -> AnimationProfileCatalogue {
        try AnimationProfileCatalogue.decode(await send(.profiles))
    }

    func send(_ command: AnimationControlCommand) async throws -> Data {
        var request = URLRequest(url: endpoint, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 4)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.setValue(token, forHTTPHeaderField: "X-ZoeOS-Owner-Token")
        request.httpBody = try JSONSerialization.data(withJSONObject: command.body)
        let config = URLSessionConfiguration.ephemeral
        config.httpShouldSetCookies = false
        config.httpCookieStorage = nil
        config.urlCache = nil
        config.urlCredentialStorage = nil
        config.connectionProxyDictionary = [:]
        config.timeoutIntervalForResource = 5
        let session = URLSession(configuration: config, delegate: NoControlRedirect(), delegateQueue: nil)
        defer { session.invalidateAndCancel() }
        let (data, response) = try await session.data(for: request)
        guard let http = response as? HTTPURLResponse, http.statusCode == 200,
              http.url == endpoint, data.count <= 65536,
              let value = try JSONSerialization.jsonObject(with: data) as? [String: Any],
              value["ok"] as? Bool == true, let result = value["result"] as? [String: Any] else {
            throw AnimationMonitorError.unavailable
        }
        return try JSONSerialization.data(withJSONObject: result)
    }
}


struct AnimationApprovedProfile: Decodable, Equatable, Sendable, Identifiable {
    let profileID: String
    let approvalSHA256: String
    let preset: String
    let width: Int
    let height: Int
    let frames: Int
    let fps: Int
    let steps: Int
    let backend: String
    let precision: String
    let deviceIndex: Int?
    var id: String { profileID }

    enum CodingKeys: String, CodingKey {
        case profileID = "profile_id", approvalSHA256 = "approval_sha256"
        case preset, width, height, frames, fps, steps, backend, precision
        case deviceIndex = "device_index"
    }

    var valid: Bool {
        guard AnimationMonitorClient.validJobID(profileID),
              approvalSHA256.range(of: "^[a-f0-9]{64}$", options: .regularExpression) != nil,
              ["base", "distilled"].contains(preset), (1...2048).contains(width),
              (1...2048).contains(height), (5...241).contains(frames), (frames - 1) % 4 == 0,
              (1...60).contains(fps), (1...100).contains(steps) else { return false }
        switch backend {
        case "cpu": return precision == "fp32" && deviceIndex == nil
        case "mps": return ["fp32", "fp16"].contains(precision) && deviceIndex == nil
        case "cuda", "rocm": return ["fp32", "fp16", "bf16"].contains(precision) && (deviceIndex.map { (0...65535).contains($0) } ?? false)
        default: return false
        }
    }
}

struct AnimationProfileCatalogue: Decodable, Sendable {
    let schemaVersion: Int
    let scope: String
    let profiles: [AnimationApprovedProfile]
    let truncated: Bool
    let legacyProfilesPresent: Bool
    let generationReady: Bool

    enum CodingKeys: String, CodingKey {
        case schemaVersion = "schema_version", scope, profiles, truncated
        case legacyProfilesPresent = "legacy_profiles_present", generationReady = "generation_ready"
    }

    static func decode(_ data: Data) throws -> Self {
        guard data.count <= 65536 else { throw AnimationMonitorError.invalidResponse }
        let result = try JSONDecoder().decode(Self.self, from: data)
        guard result.schemaVersion == 1, result.scope == "approved_profile_catalogue",
              !result.generationReady, result.profiles.count <= 100,
              Set(result.profiles.map(\.profileID)).count == result.profiles.count,
              result.profiles.allSatisfy(\.valid) else { throw AnimationMonitorError.invalidResponse }
        return result
    }
}

// Local draft only. No approval token, submission or network transfer is produced.
struct AnimationRequestDraft: Equatable, Sendable {
    let profile: AnimationApprovedProfile
    let referenceImage: URL
    let drivingVideo: URL
    let prompt: String

    init(profile: AnimationApprovedProfile, referenceImage: URL, drivingVideo: URL, prompt: String) throws {
        let text = prompt.trimmingCharacters(in: .whitespacesAndNewlines)
        guard profile.valid, !text.isEmpty, text.utf8.count <= 4096 else { throw AnimationMonitorError.invalidSelection }
        self.profile = profile
        self.referenceImage = try Self.media(referenceImage, extensions: ["png", "jpg", "jpeg", "webp"])
        self.drivingVideo = try Self.media(drivingVideo, extensions: ["mp4", "mov", "mkv", "webm"])
        self.prompt = text
    }

    private static func media(_ url: URL, extensions: Set<String>) throws -> URL {
        guard url.isFileURL, url.path.hasPrefix("/"), extensions.contains(url.pathExtension.lowercased()) else {
            throw AnimationMonitorError.invalidSelection
        }
        let resolved = url.resolvingSymlinksInPath()
        guard extensions.contains(resolved.pathExtension.lowercased()),
              (try? resolved.resourceValues(forKeys: [.isRegularFileKey]).isRegularFile) == true else {
            throw AnimationMonitorError.invalidSelection
        }
        return resolved
    }
}
