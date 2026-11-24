import SwiftUI

/// Standalone planning view; requires app target integration.
struct PlanningDashboard: View {
    let supervisor: PlanningConnectionSupervisor
    @State private var prompt = ""
    @State private var mode = "text_to_video"
    @State private var imageReference = ""
    @State private var characterReference = ""
    @State private var rigReference = ""
    @State private var audioReference = ""
    @State private var cameraMotion = ""
    @State private var bodyMotion = ""
    @State private var width = 768
    @State private var height = 512
    @State private var fps = 24
    @State private var duration = 5.0

    private func reference(_ value: String) -> String? {
        let trimmed = value.trimmingCharacters(in: .whitespacesAndNewlines)
        return trimmed.isEmpty ? nil : trimmed
    }

    private var request: PlanningBridgeClient.Request {
        .init(prompt: prompt, task: mode,
              image_reference: reference(imageReference),
              character_reference: reference(characterReference),
              rig_reference: reference(rigReference),
              audio_reference: reference(audioReference),
              camera_motion: cameraMotion, body_motion: bodyMotion,
              width: width, height: height, fps: fps, duration_seconds: duration)
    }
    @State private var jobs: [PlanningBridgeClient.Job] = []
    @State private var busy = false
    @State private var status = "Not connected"

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("Zoe Animation Studio").font(.title)
            Text(status).font(.caption)
            Text("Planning only — rendering disabled").foregroundColor(.secondary)
            TextEditor(text: $prompt).frame(minHeight: 80, maxHeight: 140)
            DisclosureGroup("Generation settings") {
                Picker("Mode", selection: $mode) {
                    Text("Text to video").tag("text_to_video")
                    Text("Image to video").tag("image_to_video")
                }
                if mode == "image_to_video" {
                    TextField("Image reference", text: $imageReference)
                }
                TextField("Character reference ID", text: $characterReference)
                TextField("Rig reference ID", text: $rigReference)
                TextField("Audio reference", text: $audioReference)
                TextField("Camera movement", text: $cameraMotion)
                TextField("Body movement", text: $bodyMotion)
                Stepper("Width: \(width)", value: $width, in: 256...2048, step: 32)
                Stepper("Height: \(height)", value: $height, in: 256...2048, step: 32)
                Picker("Frame rate", selection: $fps) {
                    ForEach([24, 25, 30, 60], id: \.self) { rate in
                        Text("\(rate) FPS").tag(rate)
                    }
                }
                Stepper("Duration: \(Int(duration)) seconds", value: $duration, in: 1...30, step: 1)
                Text("Requested frames: \(Int((duration * Double(fps)).rounded()))")
                    .font(.caption)
                Text("References are metadata only; assets are not loaded or verified.")
                    .font(.caption).foregroundColor(.secondary)
            }.disabled(busy)
            HStack {
                Button("Submit") {
                    run(.init(command: "submit", request: request))
                }.disabled(busy || reference(prompt) == nil || (mode == "image_to_video" && reference(imageReference) == nil))
                Button("Recover jobs") { run(.init(command: "recover")) }
                    .disabled(busy)
                if busy { ProgressView().controlSize(.small) }
            }
            List(jobs, id: \.id) { job in
                VStack(alignment: .leading) {
                    Text(job.id).font(.caption)
                    Text(job.state.capitalized)
                    if let error = job.error { Text(error).font(.caption) }
                    HStack {
                        Button("Prepare") { run(.init(command: "prepare", job_id: job.id)) }
                            .disabled(busy || job.state != "queued")
                        Button("Cancel") { run(.init(command: "cancel", job_id: job.id)) }
                            .disabled(busy || !["queued", "blocked"].contains(job.state))
                        Button("Retry") { run(.init(command: "retry", job_id: job.id)) }
                            .disabled(busy || job.state != "failed")
                    }.buttonStyle(.borderless)
                }
            }
        }.padding()
    }

    @MainActor private func run(_ command: PlanningBridgeClient.Command) {
        guard !busy else { return }
        busy = true
        Task { @MainActor in
            defer { busy = false }
            do {
                let response = try await supervisor.send(command)
                guard response.ok else {
                    status = response.error ?? "Request rejected"
                    return
                }
                status = "Backend responded"
                if let recovered = response.jobs { jobs = recovered }
                if let job = response.job {
                    jobs.removeAll { $0.id == job.id }
                    jobs.append(job)
                }
            } catch {
                status = "Communication failed: \(error.localizedDescription)"
            }
        }
    }
}
