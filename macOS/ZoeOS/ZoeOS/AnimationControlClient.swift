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
    case launchPreflight(jobID: String)
    case startGeneration(jobID: String, approvalSHA256: String)
    case managedLaunchStatus
    case cancelManagedLaunch(jobID: String, launchID: String)
    case preparedMedia
    case beginNativeMedia(profile: AnimationApprovedProfile, imageExtension: String, videoExtension: String)
    case finishNativeMedia(grant: String, prompt: String)
    case preparedDetail(ticket: String)
    case submitPrepared(ticket: String, approvalSHA256: String)
    case cancel(jobID: String, attemptID: String)
    case priority(jobID: String, expected: Int, new: Int)

    fileprivate var body: [String: Any] {
        get throws {
            switch self {
            case .inspect: return ["action": "inspect"]
            case .queue: return ["action": "queue"]
            case .profiles: return ["action": "profiles"]
            case let .launchPreflight(jobID):
                guard AnimationMonitorClient.validJobID(jobID) else { throw AnimationMonitorError.invalidSelection }
                return ["action": "launch_preflight", "job_id": jobID, "approved": true]
            case let .startGeneration(jobID, digest):
                guard AnimationMonitorClient.validJobID(jobID), AnimationPreparedReview.validDigest(digest) else { throw AnimationMonitorError.invalidSelection }
                return ["action": "start_generation", "job_id": jobID, "approval_sha256": digest, "approved": true]
            case .managedLaunchStatus: return ["action": "managed_launch_status"]
            case let .cancelManagedLaunch(jobID, launchID):
                guard AnimationMonitorClient.validJobID(jobID), AnimationManagedReceipt.validID(launchID) else { throw AnimationMonitorError.invalidSelection }
                return ["action": "cancel_managed_launch", "job_id": jobID, "launch_id": launchID, "approved": true]
            case .preparedMedia: return ["action": "prepared_media"]
            case let .beginNativeMedia(profile, imageExtension, videoExtension):
                guard profile.valid, ["png", "jpg", "jpeg", "webp"].contains(imageExtension), ["mp4", "mov", "mkv", "webm"].contains(videoExtension) else { throw AnimationMonitorError.invalidSelection }
                return ["action": "begin_native_media", "profile_id": profile.profileID, "approval_sha256": profile.approvalSHA256, "image_extension": imageExtension, "video_extension": videoExtension, "approved": true]
            case let .finishNativeMedia(grant, prompt):
                guard AnimationPreparedReview.validDigest(grant), !prompt.isEmpty, prompt.utf8.count <= 4096 else { throw AnimationMonitorError.invalidSelection }
                return ["action": "finish_native_media", "grant": grant, "prompt": prompt, "approved": true]
            case let .preparedDetail(ticket):
                guard AnimationPreparedReview.validDigest(ticket) else { throw AnimationMonitorError.invalidSelection }
                return ["action": "prepared_detail", "ticket": ticket]
            case let .submitPrepared(ticket, approvalSHA256):
                guard AnimationPreparedReview.validDigest(ticket), AnimationPreparedReview.validDigest(approvalSHA256) else {
                    throw AnimationMonitorError.invalidSelection
                }
                return ["action": "submit_prepared", "ticket": ticket, "approval_sha256": approvalSHA256, "approved": true]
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

    func launchPreflight(jobID: String, approved: Bool) async throws -> AnimationLaunchPreflight {
        guard approved else { throw AnimationMonitorError.invalidSelection }
        let result = try JSONDecoder().decode(AnimationLaunchPreflight.self, from: await send(.launchPreflight(jobID: jobID), timeout: 300))
        guard result.valid, result.jobID == jobID else { throw AnimationMonitorError.invalidResponse }
        return result
    }

    func startGeneration(_ preflight: AnimationLaunchPreflight, approved: Bool) async throws -> AnimationManagedReceipt {
        guard approved, preflight.valid, preflight.status == "preflight_passed" else { throw AnimationMonitorError.invalidSelection }
        let receipt = try JSONDecoder().decode(AnimationManagedReceipt.self, from: await send(.startGeneration(jobID: preflight.jobID, approvalSHA256: preflight.approvalSHA256)))
        guard receipt.valid, receipt.jobID == preflight.jobID else { throw AnimationMonitorError.invalidResponse }
        return receipt
    }

    func managedStatus() async throws -> AnimationManagedReceipt? {
        let value = try JSONDecoder().decode(AnimationManagedStatus.self, from: await send(.managedLaunchStatus))
        guard value.scope == "managed_launch_status", !value.generationReady, value.receipt?.valid != false else { throw AnimationMonitorError.invalidResponse }
        return value.receipt
    }

    func profiles() async throws -> AnimationProfileCatalogue {
        try AnimationProfileCatalogue.decode(await send(.profiles))
    }

    func handover(_ draft: AnimationRequestDraft, approved: Bool) async throws -> AnimationPreparedReview {
        guard approved else { throw AnimationMonitorError.invalidSelection }
        let imageExtension = draft.referenceImage.pathExtension.lowercased()
        let videoExtension = draft.drivingVideo.pathExtension.lowercased()
        let data = try await send(.beginNativeMedia(profile: draft.profile, imageExtension: imageExtension, videoExtension: videoExtension), timeout: 300)
        let grant = try JSONDecoder().decode(AnimationNativeGrant.self, from: data)
        try await Task.detached(priority: .utility) { try grant.copy(draft) }.value
        try Task.checkCancellation()
        let review = try JSONDecoder().decode(AnimationPreparedReview.self, from: await send(.finishNativeMedia(grant: grant.grant, prompt: draft.prompt), timeout: 300))
        guard review.valid, review.profileID == draft.profile.profileID else { throw AnimationMonitorError.invalidResponse }
        return review
    }

    func preparedMedia() async throws -> AnimationPreparedReviews {
        try AnimationPreparedReviews.decode(await send(.preparedMedia))
    }

    func preparedDetail(_ review: AnimationPreparedReview) async throws -> AnimationPreparedDetail {
        guard review.valid else { throw AnimationMonitorError.invalidSelection }
        let data = try await send(.preparedDetail(ticket: review.ticket))
        let detail = try JSONDecoder().decode(AnimationPreparedDetail.self, from: data)
        guard detail.review == review, !detail.prompt.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty,
              detail.prompt.utf8.count <= 4096 else { throw AnimationMonitorError.invalidResponse }
        return detail
    }

    func submitPrepared(_ review: AnimationPreparedReview, approved: Bool) async throws -> AnimationQueuedReceipt {
        guard approved, review.valid else { throw AnimationMonitorError.invalidSelection }
        let data = try await send(.submitPrepared(ticket: review.ticket, approvalSHA256: review.approvalSHA256))
        let result = try JSONDecoder().decode(AnimationQueuedReceipt.self, from: data)
        guard result.jobID == review.jobID, result.status == "queued", !result.generationReady else {
            throw AnimationMonitorError.invalidResponse
        }
        return result
    }

    func send(_ command: AnimationControlCommand, timeout: TimeInterval = 4) async throws -> Data {
        var request = URLRequest(url: endpoint, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: timeout)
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
        config.timeoutIntervalForResource = timeout + 1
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

struct AnimationPreparedReview: Decodable, Equatable, Sendable {
    let ticket: String
    let jobID: String
    let profileID: String
    let approvalSHA256: String
    let referenceSHA256: String
    let referenceBytes: Int
    let drivingSHA256: String
    let drivingBytes: Int
    let generationReady: Bool

    enum CodingKeys: String, CodingKey {
        case ticket, jobID = "job_id", profileID = "profile_id"
        case approvalSHA256 = "approval_sha256", referenceSHA256 = "reference_sha256"
        case referenceBytes = "reference_bytes", drivingSHA256 = "driving_sha256", drivingBytes = "driving_bytes"
        case generationReady = "generation_ready"
    }

    static func validDigest(_ value: String) -> Bool {
        value.utf8.count == 64 && value.utf8.allSatisfy { (48...57).contains($0) || (97...102).contains($0) }
    }

    var valid: Bool {
        !generationReady && AnimationMonitorClient.validJobID(jobID) && AnimationMonitorClient.validJobID(profileID) &&
        [ticket, approvalSHA256, referenceSHA256, drivingSHA256].allSatisfy(Self.validDigest) &&
        (1...64 * 1024 * 1024).contains(referenceBytes) && (1...512 * 1024 * 1024).contains(drivingBytes)
    }
}

struct AnimationPreparedReviews: Decodable, Sendable {
    let scope: String
    let reviews: [AnimationPreparedReview]
    let generationReady: Bool
    enum CodingKeys: String, CodingKey {
        case scope, reviews, generationReady = "generation_ready"
    }
    static func decode(_ data: Data) throws -> Self {
        guard data.count <= 65536 else { throw AnimationMonitorError.invalidResponse }
        let result = try JSONDecoder().decode(Self.self, from: data)
        guard result.scope == "prepared_media_reviews", !result.generationReady, result.reviews.count <= 8,
              Set(result.reviews.map(\.ticket)).count == result.reviews.count,
              result.reviews.allSatisfy(\.valid) else { throw AnimationMonitorError.invalidResponse }
        return result
    }
}

struct AnimationQueuedReceipt: Decodable, Sendable {
    let jobID: String
    let status: String
    let generationReady: Bool
    enum CodingKeys: String, CodingKey {
        case jobID = "job_id", status, generationReady = "generation_ready"
    }
}

struct AnimationPreparedDetail: Decodable, Sendable {
    let review: AnimationPreparedReview
    let prompt: String
    private enum CodingKeys: String, CodingKey { case prompt }
    init(from decoder: Decoder) throws {
        review = try AnimationPreparedReview(from: decoder)
        prompt = try decoder.container(keyedBy: CodingKeys.self).decode(String.self, forKey: .prompt)
    }
}

private struct AnimationNativeGrant: Decodable, Sendable {
    let scope: String
    let grant: String
    let directory: String
    let referenceName: String
    let drivingName: String
    let generationReady: Bool
    enum CodingKeys: String, CodingKey {
        case scope, grant, directory
        case referenceName = "reference_name", drivingName = "driving_name", generationReady = "generation_ready"
    }

    func copy(_ draft: AnimationRequestDraft) throws {
        let folder = URL(fileURLWithPath: directory, isDirectory: true)
        guard scope == "native_media_grant", !generationReady, AnimationPreparedReview.validDigest(grant),
              directory.hasPrefix("/"), folder.lastPathComponent == ".native-media-" + grant,
              referenceName == "reference." + draft.referenceImage.pathExtension.lowercased(),
              drivingName == "driving." + draft.drivingVideo.pathExtension.lowercased(),
              (try folder.resourceValues(forKeys: [.isDirectoryKey, .isSymbolicLinkKey])).isDirectory == true,
              (try folder.resourceValues(forKeys: [.isSymbolicLinkKey])).isSymbolicLink == false else {
            throw AnimationMonitorError.invalidResponse
        }
        try Self.copyFile(draft.referenceImage, to: folder.appendingPathComponent(referenceName), limit: 64 * 1024 * 1024)
        try Self.copyFile(draft.drivingVideo, to: folder.appendingPathComponent(drivingName), limit: 512 * 1024 * 1024)
    }

    private static func copyFile(_ source: URL, to destination: URL, limit: Int) throws {
        let values = try source.resourceValues(forKeys: [.isRegularFileKey, .fileSizeKey])
        guard values.isRegularFile == true, let size = values.fileSize, (1...limit).contains(size),
              !FileManager.default.fileExists(atPath: destination.path) else { throw AnimationMonitorError.invalidSelection }
        let input = try FileHandle(forReadingFrom: source)
        defer { try? input.close() }
        guard FileManager.default.createFile(atPath: destination.path, contents: nil, attributes: [.posixPermissions: 0o600]) else { throw AnimationMonitorError.unavailable }
        let output = try FileHandle(forWritingTo: destination)
        defer { try? output.close() }
        var count = 0
        while let chunk = try input.read(upToCount: 1024 * 1024), !chunk.isEmpty {
            count += chunk.count
            guard count <= limit, count <= size else { throw AnimationMonitorError.invalidSelection }
            try output.write(contentsOf: chunk)
        }
        guard count == size else { throw AnimationMonitorError.invalidSelection }
        try output.synchronize()
    }
}

struct AnimationLaunchPreflight: Decodable, Sendable {
    let scope: String
    let jobID: String
    let approvalSHA256: String
    let backend: String
    let precision: String
    let status: String
    let reasons: [String]
    let generationReady: Bool
    let modelLoaded: Bool
    enum CodingKeys: String, CodingKey {
        case scope, jobID = "job_id", approvalSHA256 = "approval_sha256"
        case backend, precision, status, reasons
        case generationReady = "generation_ready", modelLoaded = "model_loaded"
    }
    var valid: Bool {
        scope == "owned_launch_preflight" && AnimationMonitorClient.validJobID(jobID) &&
        AnimationPreparedReview.validDigest(approvalSHA256) && ["cpu", "cuda", "rocm", "mps"].contains(backend) &&
        ["fp32", "fp16", "bf16"].contains(precision) && ["blocked", "preflight_passed"].contains(status) &&
        reasons.count <= 32 && reasons.allSatisfy { $0.utf8.count <= 128 } &&
        (status == "preflight_passed" ? reasons.isEmpty : !reasons.isEmpty) && !generationReady && !modelLoaded
    }
}

struct AnimationManagedReceipt: Decodable, Sendable {
    let scope: String
    let jobID: String
    let launchID: String
    let status: String
    let outcome: String?
    let cancellationRequested: Bool
    let generationReady: Bool
    enum CodingKeys: String, CodingKey {
        case scope, jobID = "job_id", launchID = "launch_id", status, outcome
        case cancellationRequested = "cancellation_requested", generationReady = "generation_ready"
    }
    static func validID(_ value: String) -> Bool {
        value.utf8.count == 32 && value.utf8.allSatisfy { (48...57).contains($0) || (97...102).contains($0) }
    }
    var valid: Bool {
        scope == "managed_launch_receipt" && AnimationMonitorClient.validJobID(jobID) && Self.validID(launchID) && !generationReady &&
        ((status == "accepted" && outcome == nil) || (status == "finished" && ["completed", "failed", "cancelled", "timed_out", "blocked", "not_selected", "cancelled_before_dispatch", "execution_uncertain"].contains(outcome ?? "")))
    }
}

private struct AnimationManagedStatus: Decodable, Sendable {
    let scope: String
    let receipt: AnimationManagedReceipt?
    let generationReady: Bool
    enum CodingKeys: String, CodingKey { case scope, receipt, generationReady = "generation_ready" }
}
