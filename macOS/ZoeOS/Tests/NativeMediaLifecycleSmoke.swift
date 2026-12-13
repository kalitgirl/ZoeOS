import Foundation
import AVFoundation
import AppKit
import CryptoKit
import ImageIO

@main struct NativeMediaLifecycleSmoke {
    static func main() async throws {
        let args = CommandLine.arguments
        let client = try AnimationControlClient(ownerURL: URL(string: args[1])!)
        let repository = URL(fileURLWithPath: args[2], isDirectory: true)
        let destination = URL(fileURLWithPath: args[3])
        let page = try await client.animationLibrary(query: "first", completedOnly: true, before: nil)
        precondition(page.items.map(\.jobID) == ["first"])
        print("PASS searchable native library")
        let acquisition = try await client.acquirePlaybackWithPreview(jobID: "first")
        let selected = acquisition.video
        precondition(acquisition.savedPreview == nil)
        let url = try selected.localURL()
        let asset = AVURLAsset(url: url)
        let seconds = CMTimeGetSeconds(try await asset.load(.duration))
        precondition(seconds.isFinite && seconds > 0)
        let generator = AVAssetImageGenerator(asset: asset)
        generator.appliesPreferredTrackTransform = true
        generator.maximumSize = CGSize(width: 320, height: 180)
        let frame = try await generator.image(at: .zero)
        precondition((1...320).contains(frame.image.width) && (1...180).contains(frame.image.height))
        let bitmap = NSBitmapImageRep(cgImage: frame.image)
        guard let jpeg = bitmap.representation(using: .jpeg, properties: [.compressionFactor: 0.65]),
              jpeg.count <= 16000 else { fatalError("bounded JPEG required") }
        let digest = SHA256.hash(data: jpeg).map { String(format: "%02x", Int($0)) }.joined()
        let payload = AnimationStoredPreview(duration: seconds, width: nil, height: nil,
            nominalFPS: nil, embeddedCreationSeconds: nil,
            jpeg: jpeg.base64EncodedString(), thumbnailSHA256: digest)
        let stored = try await client.previewCatalogue(video: selected, storing: payload)
        precondition(stored.stored)
        print("PASS decoded and persisted native thumbnail")
        let player = AVPlayer(url: url)
        player.isMuted = true
        player.play()
        let deadline = Date().addingTimeInterval(8)
        while CMTimeGetSeconds(player.currentTime()) < 0.2 && Date() < deadline {
            try await Task.sleep(nanoseconds: 50_000_000)
        }
        let elapsed = CMTimeGetSeconds(player.currentTime())
        player.pause()
        player.replaceCurrentItem(with: nil)
        precondition(elapsed >= 0.2)
        print("PASS native playback clock")
        try await client.releasePlayback(leaseID: selected.leaseID!, stopped: true)
        let firstActive = try await client.inspectPlaybackLease(video: selected)
        precondition(!firstActive)
        print("PASS exact lease release reconciliation")
        let restored = try await client.acquirePlaybackWithPreview(jobID: "first")
        guard let saved = restored.savedPreview, let data = Data(base64Encoded: saved.jpeg),
              data == jpeg, saved.thumbnailSHA256 == digest,
              let source = CGImageSourceCreateWithData(data as CFData, nil),
              let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else {
            fatalError("thumbnail restoration failed")
        }
        precondition(image.width == frame.image.width && image.height == frame.image.height)
        print("PASS persisted JPEG restoration and ImageIO decoding")
        let receipt = try await AnimationMonitorClient.exportVideo(repository: repository, video: restored.video,
            destination: destination, approved: true)
        let exported = try Data(contentsOf: destination)
        let original = try Data(contentsOf: restored.video.localURL())
        precondition(exported == original && receipt.artifactSHA256 == selected.artifactSHA256)
        print("PASS native export bridge and byte equality")
        do {
            _ = try await AnimationMonitorClient.exportVideo(repository: repository, video: restored.video,
                destination: destination, approved: true)
            fatalError("overwrite accepted")
        } catch AnimationMonitorError.unavailable { }
        print("PASS no overwrite")
        try await client.releasePlayback(leaseID: restored.video.leaseID!, stopped: true)
        let active = try await client.inspectPlaybackLease(video: restored.video)
        precondition(!active)
        let cache = try await client.playbackCache()
        precondition(cache.activeLeases == 0)
        print("PASS final lease inventory empty")
    }
}
