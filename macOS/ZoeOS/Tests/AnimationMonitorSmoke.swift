import Foundation

@main struct MonitorSmoke {
    static func main() async throws {
        let args = CommandLine.arguments
        let root = URL(fileURLWithPath: args[1], isDirectory: true)
        let repository = URL(fileURLWithPath: args[2], isDirectory: true)
        precondition(AnimationMonitorClient.validJobID("job_1-A"))
        precondition(!AnimationMonitorClient.validJobID("../escape"))
        let json = Data("""
        {"schema_version":1,"scope":"read_only_job_monitor","job":{"job_id":"test","status":"active","stage":"inference","elapsed_seconds_at_stage":4.5,"total_elapsed_seconds":null,"generation_ready":false}}
        """.utf8)
        let sample = try AnimationMonitorEnvelope.decode(json, expectedJobID: "test")
        precondition(sample.stage == "inference" && sample.elapsedSecondsAtStage == 4.5)
        do { _ = try AnimationMonitorEnvelope.decode(json, expectedJobID: "other"); fatalError("mismatched job accepted") }
        catch AnimationMonitorError.invalidResponse { }
        let live = try await AnimationMonitorClient.snapshot(repository: repository, journal: root, jobID: "missing")
        precondition(live.status == "not_started")
        precondition(try! FileManager.default.contentsOfDirectory(atPath: root.path).isEmpty)
        print("PASS: Swift decoding, job identity, ID validation and actual Python CLI subprocess")
    }
}
