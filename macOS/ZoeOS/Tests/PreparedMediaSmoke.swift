import Foundation

@main struct PreparedMediaSmoke {
    static func main() async throws {
        let client = try AnimationControlClient(ownerURL: URL(string: CommandLine.arguments[1])!)
        let result = try await client.preparedMedia()
        precondition(result.reviews.count == 1)
        let review = result.reviews[0]
        precondition(review.jobID == "media" && review.profileID == "fixture" && review.referenceBytes == 13)
        do { _ = try await client.submitPrepared(review, approved: false); fatalError("unapproved submission") }
        catch AnimationMonitorError.invalidSelection { }
        let receipt = try await client.submitPrepared(review, approved: true)
        precondition(receipt.jobID == "media" && receipt.status == "queued" && !receipt.generationReady)
        let queue = try await client.ownedQueue()
        precondition(queue.jobs.count == 1 && queue.jobs[0].jobID == "media")
        do { _ = try await client.submitPrepared(review, approved: true); fatalError("replayed ticket") }
        catch AnimationMonitorError.unavailable { }
        print("PASS: native prepared-media review, explicit approval, queued receipt and replay rejection")
    }
}
