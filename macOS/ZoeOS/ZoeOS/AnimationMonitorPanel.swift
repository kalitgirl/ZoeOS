import SwiftUI
import AppKit

struct AnimationMonitorPanel: View {
    @State private var journal: URL?
    @State private var jobID = ""
    @State private var selection: Selection?
    @State private var snapshots: [AnimationJobSnapshot] = []
    @State private var allJobs = true
    @State private var truncated = false
    @State private var message: String?

    private struct Selection: Equatable {
        let journal: URL
        let jobID: String?
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Label("Animation monitor", systemImage: "waveform.path.ecg")
                .font(.headline)
            Text("Read-only local generation status")
                .font(.caption).foregroundStyle(.secondary)
            Button("Choose journal directory…") { chooseDirectory() }
            if let journal {
                Text(journal.lastPathComponent).font(.caption)
                    .lineLimit(1)
            }
            Toggle("All queued jobs", isOn: $allJobs).disabled(selection != nil)
            if !allJobs {
                TextField("Job ID", text: $jobID)
                    .textFieldStyle(.roundedBorder)
                    .disabled(selection != nil)
            }
            HStack {
                Button("Monitor") {
                    guard let journal else { return }
                    snapshots = []
                    truncated = false
                    message = nil
                    selection = Selection(journal: journal, jobID: allJobs ? nil : jobID)
                }
                .disabled(selection != nil || journal == nil || (!allJobs && !AnimationMonitorClient.validJobID(jobID)))
                Button("Stop") { selection = nil }
                    .disabled(selection == nil)
            }
            Divider()
            if truncated { Text("Showing first 100 jobs").font(.caption) }
            ScrollView {
                ForEach(snapshots, id: \.jobID) { snapshot in
                VStack(alignment: .leading, spacing: 8) {
                    Text(snapshot.jobID).font(.headline).lineLimit(2)
                    LabeledContent("Status", value: readable(snapshot.status))
                    if let backend = snapshot.backend, let precision = snapshot.precision {
                        LabeledContent("Requested runtime", value: "\(backend.uppercased()) · \(precision.uppercased())")
                    }
                    if let index = snapshot.gpuIndex { LabeledContent("Reserved GPU", value: String(index)) }
                    if let state = snapshot.batchState ?? snapshot.claimState {
                        LabeledContent("Reservation", value: readable(state))
                    }
                    LabeledContent("Last observed stage", value: snapshot.stage.map(readable) ?? "Unavailable")
                    if let elapsed = snapshot.totalElapsedSeconds {
                        LabeledContent("Total elapsed", value: duration(elapsed))
                    } else if let elapsed = snapshot.elapsedSecondsAtStage {
                        LabeledContent("Elapsed at stage", value: duration(elapsed))
                    } else {
                        LabeledContent("Elapsed", value: "Unavailable")
                    }
                    if let sample = snapshot.resources {
                        Text("Resource samples at last stage")
                            .font(.caption).foregroundStyle(.secondary)
                        if let rss = sample.rssBytes {
                            LabeledContent("Worker RAM", value: ByteCountFormatter.string(fromByteCount: rss, countStyle: .memory))
                        }
                        if let allocated = sample.torchAllocatedBytes {
                            LabeledContent("Tensor memory", value: ByteCountFormatter.string(fromByteCount: allocated, countStyle: .memory))
                        }
                        if let cpu = sample.cpuTimeNS {
                            LabeledContent("Worker CPU time", value: duration(Double(cpu) / 1e9))
                        }
                    }
                    Text("Completion estimate unavailable")
                        .font(.caption).foregroundStyle(.secondary)
                }
                .font(.callout)
                .padding(8)
                Divider()
                }
            }
            if let message {
                Text(message).font(.caption).foregroundStyle(.secondary)
            }
            Spacer(minLength: 0)
        }
        .padding(16)
        .frame(width: 300)
        .task(id: selection) {
            guard let current = selection else { return }
            await monitor(current)
        }
    }

    @MainActor private func chooseDirectory() {
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.allowsMultipleSelection = false
        if panel.runModal() == .OK, let url = panel.url {
            selection = nil
            snapshots = []
            truncated = false
            message = nil
            journal = url
        }
    }

    @MainActor private func monitor(_ current: Selection) async {
        do {
            let repository = try RuntimeLocator.locateRepository()
            while !Task.isCancelled && selection == current {
                if let jobID = current.jobID {
                    let latest = try await AnimationMonitorClient.snapshot(repository: repository,
                        journal: current.journal, jobID: jobID)
                    guard !Task.isCancelled, selection == current else { return }
                    snapshots = [latest]
                    if !["active", "not_started", "uninitialised"].contains(latest.status) {
                        selection = nil
                        return
                    }
                } else {
                    let latest = try await AnimationMonitorClient.queueSnapshot(repository: repository, journal: current.journal)
                    guard !Task.isCancelled, selection == current else { return }
                    snapshots = latest.jobs
                    truncated = latest.truncated
                }
                try await Task.sleep(for: .seconds(2))
            }
        } catch is CancellationError {
            return
        } catch {
            guard !Task.isCancelled, selection == current else { return }
            message = error.localizedDescription
            selection = nil
        }
    }

    private func readable(_ value: String) -> String {
        value.replacingOccurrences(of: "_", with: " ").capitalized
    }

    private func duration(_ seconds: Double) -> String {
        String(format: "%.1f s", seconds)
    }
}
