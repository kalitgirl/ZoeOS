import Foundation

@main struct ProfileCatalogueSmoke {
    static func main() async throws {
        let args = CommandLine.arguments
        let client = try AnimationControlClient(ownerURL: URL(string: args[1])!)
        let result = try await client.profiles()
        precondition(result.profiles.count == 1 && !result.legacyProfilesPresent)
        let profile = result.profiles[0]
        precondition(profile.profileID == "fixture" && profile.width == 64 && profile.frames == 5)
        let image = URL(fileURLWithPath: args[2])
        let video = URL(fileURLWithPath: args[3])
        let draft = try AnimationRequestDraft(profile: profile, referenceImage: image, drivingVideo: video, prompt: "  animate  ")
        precondition(draft.prompt == "animate" && draft.profile == profile)
        for prompt in ["  ", String(repeating: "a", count: 4097)] {
            do { _ = try AnimationRequestDraft(profile: profile, referenceImage: image, drivingVideo: video, prompt: prompt); fatalError("invalid prompt accepted") }
            catch AnimationMonitorError.invalidSelection { }
        }
        do { _ = try AnimationRequestDraft(profile: profile, referenceImage: video, drivingVideo: video, prompt: "animate"); fatalError("invalid image accepted") }
        catch AnimationMonitorError.invalidSelection { }
        let missing = image.deletingLastPathComponent().appendingPathComponent("missing.png")
        do { _ = try AnimationRequestDraft(profile: profile, referenceImage: missing, drivingVideo: video, prompt: "animate"); fatalError("missing file accepted") }
        catch AnimationMonitorError.invalidSelection { }
        print("PASS: Swift authenticated catalogue, immutable local draft, invalid media and prompt rejection")
    }
}
