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
    case cancel(jobID: String, attemptID: String)
    case priority(jobID: String, expected: Int, new: Int)

    fileprivate var body: [String: Any] {
        get throws {
            switch self {
            case .inspect: return ["action": "inspect"]
            case .queue: return ["action": "queue"]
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
