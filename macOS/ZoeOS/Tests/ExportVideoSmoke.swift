import Foundation

@main struct ExportVideoSmoke {
    static func main() async throws {
        let args = CommandLine.arguments
        let client = try AnimationControlClient(ownerURL: URL(string: args[1])!)
        let video = try await client.acquirePlayback(jobID: "first")
        let repository = URL(fileURLWithPath: args[2], isDirectory: true)
        let destination = URL(fileURLWithPath: args[3])
        do {
            _ = try await AnimationMonitorClient.exportVideo(repository: repository, video: video, destination: destination, approved: false)
            fatalError("unapproved export")
        } catch AnimationMonitorError.invalidSelection { }
        let receipt = try await AnimationMonitorClient.exportVideo(repository: repository, video: video, destination: destination, approved: true)
        precondition(receipt.artifactSHA256 == video.artifactSHA256 && !receipt.originalModified)
        let sourceBytes = try Data(contentsOf: video.localURL())
        let exportedBytes = try Data(contentsOf: destination)
        precondition(sourceBytes == exportedBytes)
        do {
            _ = try await AnimationMonitorClient.exportVideo(repository: repository, video: video, destination: destination, approved: true)
            fatalError("overwrite accepted")
        } catch AnimationMonitorError.unavailable { }
        try await client.releasePlayback(leaseID: video.leaseID!, stopped: true)
        print("PASS: native verified export, byte equality, consent, no overwrite and lease release")
    }
}
