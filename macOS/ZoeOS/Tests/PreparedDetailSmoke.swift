import Foundation

@main struct PreparedDetailSmoke {
    static func main() async throws {
        let client = try AnimationControlClient(ownerURL: URL(string: CommandLine.arguments[1])!)
        let result = try await client.preparedMedia()
        precondition(result.reviews.count == 1)
        let review = result.reviews[0]
        let detail = try await client.preparedDetail(review)
        precondition(detail.review == review && detail.prompt == "fixture")
        let receipt = try await client.submitPrepared(detail.review, approved: true)
        precondition(receipt.jobID == "media" && receipt.status == "queued" && !receipt.generationReady)
        do { _ = try await client.preparedDetail(review); fatalError("consumed review still available") }
        catch AnimationMonitorError.unavailable { }
        print("PASS: detailed native review, exact ticket binding, queued receipt and consumed review rejection")
    }
}
