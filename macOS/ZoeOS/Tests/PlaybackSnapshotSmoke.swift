import Foundation

@main struct PlaybackSnapshotSmoke {
    static func main() async throws {
        let client = try AnimationControlClient(ownerURL: URL(string: CommandLine.arguments[1])!)
        let source = try await client.retrieveVideo(jobID: "first")
        let copy = try await client.preparePlayback(jobID: "first")
        let url = try copy.localURL()
        precondition(copy.path != source.path && copy.artifactSHA256 == source.artifactSHA256)
        let originalBytes = try Data(contentsOf: source.localURL())
        let copiedBytes = try Data(contentsOf: url)
        precondition(originalBytes == copiedBytes)
        let second = try await client.preparePlayback(jobID: "first")
        precondition(second.path == copy.path)
        print("PASS: native verified playback snapshot and cache reuse")
    }
}
