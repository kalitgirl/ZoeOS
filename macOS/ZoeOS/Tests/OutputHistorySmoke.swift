import Foundation

@main struct OutputHistorySmoke {
    static func main() async throws {
        let client = try AnimationControlClient(ownerURL: URL(string: CommandLine.arguments[1])!)
        let page = try await client.generationHistory()
        precondition(page.items.map(\.jobID) == ["second", "first"])
        precondition(page.items[1].artifactCandidate && !page.contentIntegrityVerified)
        let video = try await client.retrieveVideo(jobID: "first")
        let url = try video.localURL()
        precondition(video.contentIntegrityVerified && !video.continuousIntegrityVerified)
        let bytes = try Data(contentsOf: url)
        precondition(bytes.count == Int(video.artifactBytes))
        do { _ = try await client.retrieveVideo(jobID: "second"); fatalError("uncompleted output accepted") }
        catch AnimationMonitorError.unavailable { }
        print("PASS: native history, verified video metadata, local file access and uncompleted output rejection")
    }
}
