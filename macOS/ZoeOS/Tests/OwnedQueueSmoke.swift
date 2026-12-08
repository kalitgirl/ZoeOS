import Foundation

@main struct OwnedQueueSmoke {
    static func main() async throws {
        let client = try AnimationControlClient(ownerURL: URL(string: CommandLine.arguments[1])!)
        let queue = try await client.ownedQueue()
        precondition(queue.jobs.count == 2)
        let first = queue.jobs.first { $0.jobID == "first" }!
        precondition(first.attemptID != nil && first.cancellationRequested == false)
        _ = try await client.send(.cancel(jobID: first.jobID, attemptID: first.attemptID!))
        let after = try await client.ownedQueue()
        precondition(after.jobs.first { $0.jobID == "first" }?.cancellationRequested == true)
        _ = try await client.send(.priority(jobID: "second", expected: 0, new: 5))
        let changed = try await client.ownedQueue()
        precondition(changed.jobs.first?.jobID == "second" && changed.jobs.first?.priority == 5)
        print("PASS: owned queue, attempt-specific cancellation and priority over loopback")
    }
}
