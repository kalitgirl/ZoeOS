import SwiftUI

/// Standalone planning view; requires app target integration.
struct PlanningDashboard: View {
    let supervisor: PlanningConnectionSupervisor
    @State private var prompt = ""
    @State private var jobs: [PlanningBridgeClient.Job] = []
    @State private var busy = false
    @State private var status = "Not connected"

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("Zoe Animation Studio").font(.title)
            Text(status).font(.caption)
            Text("Planning only — rendering disabled").foregroundColor(.secondary)
            TextEditor(text: $prompt).frame(minHeight: 80, maxHeight: 140)
            HStack {
                Button("Submit") {
                    run(.init(command: "submit", request: .init(prompt: prompt)))
                }.disabled(busy || prompt.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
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
