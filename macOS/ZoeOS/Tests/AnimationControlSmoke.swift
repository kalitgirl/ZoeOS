import Foundation

@main struct AnimationControlSmoke {
    struct Inspection: Decodable { let jobs: [AnimationControlAttempt] }
    static func main() async throws {
        let owner = URL(string: CommandLine.arguments[1])!
        let client = try AnimationControlClient(ownerURL: owner)
        for invalid in ["http://example.org:80/session/" + String(repeating: "a", count: 43),
                        owner.absoluteString + "?x=1"] {
            do { _ = try AnimationControlClient(ownerURL: URL(string: invalid)!); fatalError("invalid owner accepted") }
            catch AnimationMonitorError.invalidSelection { }
        }
        let inspection = try JSONDecoder().decode(Inspection.self, from: await client.send(.inspect))
        precondition(inspection.jobs.count == 1 && !inspection.jobs[0].cancellationRequested)
        let target = inspection.jobs[0]
        _ = try await client.send(.cancel(jobID: target.jobID, attemptID: target.attemptID))
        let after = try JSONDecoder().decode(Inspection.self, from: await client.send(.inspect))
        precondition(after.jobs[0].cancellationRequested)
        _ = try await client.send(.priority(jobID: "second", expected: 0, new: 5))
        do { _ = try await client.send(.priority(jobID: "second", expected: 0, new: 6)); fatalError("stale edit accepted") }
        catch AnimationMonitorError.unavailable { }
        print("PASS: native Swift owner transport, cancellation and priority against actual loopback endpoint")
    }
}
