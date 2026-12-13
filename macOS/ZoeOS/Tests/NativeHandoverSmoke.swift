import Foundation

@main struct NativeHandoverSmoke {
    static func main() async throws {
        let args = CommandLine.arguments
        let client = try AnimationControlClient(ownerURL: URL(string: args[1])!)
        let catalogue = try await client.profiles()
        let profile = catalogue.profiles[0]
        let draft = try AnimationRequestDraft(profile: profile, referenceImage: URL(fileURLWithPath: args[2]),
                                               drivingVideo: URL(fileURLWithPath: args[3]), prompt: "native handover")
        do { _ = try await client.handover(draft, approved: false); fatalError("unapproved handover") }
        catch AnimationMonitorError.invalidSelection { }
        let review = try await client.handover(draft, approved: true)
        let detail = try await client.preparedDetail(review)
        precondition(detail.prompt == draft.prompt && review.profileID == profile.profileID)
        let receipt = try await client.submitPrepared(review, approved: true)
        precondition(receipt.status == "queued" && !receipt.generationReady)
        print("PASS: native local media copy, host review and approved queue receipt")
    }
}
