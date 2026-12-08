import SwiftUI
import AppKit

struct AnimationMonitorPanel: View {
    @State private var journal: URL?
    @State private var jobID = ""
    @State private var selection: Selection?
    @State private var snapshot: AnimationJobSnapshot?
    @State private var message: String?

    private struct Selection: Equatable {
        let journal: URL
        let jobID: String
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
            TextField("Job ID", text: $jobID)
                .textFieldStyle(.roundedBorder)
                .disabled(selection != nil)
            HStack {
                Button("Monitor") {
                    guard let journal else { return }
                    snapshot = nil
                    message = nil
                    selection = Selection(journal: journal, jobID: jobID)
                }
                .disabled(selection != nil || journal == nil || !AnimationMonitorClient.validJobID(jobID))
                Button("Stop") { selection = nil }
                    .disabled(selection == nil)
            }
            Divider()
            if let snapshot {
                VStack(alignment: .leading, spacing: 8) {
                    Text(snapshot.jobID).font(.headline).lineLimit(2)
                    LabeledContent("Status", value: readable(snapshot.status))
                    LabeledContent("Last observed stage", value: snapshot.stage.map(readable) ?? "Unavailable")
                    if let elapsed = snapshot.totalElapsedSeconds {
                        LabeledContent("Total elapsed", value: duration(elapsed))
                    } else if let elapsed = snapshot.elapsedSecondsAtStage {
                        LabeledContent("Elapsed at stage", value: duration(elapsed))
                    } else {
                        LabeledContent("Elapsed", value: "Unavailable")
                    }
                    Text("Completion estimate unavailable")
                        .font(.caption).foregroundStyle(.secondary)
                }
                .font(.callout)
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
            snapshot = nil
            message = nil
            journal = url
        }
    }

    @MainActor private func monitor(_ current: Selection) async {
        do {
            let repository = try RuntimeLocator.locateRepository()
            while !Task.isCancelled && selection == current {
                let latest = try await AnimationMonitorClient.snapshot(repository: repository,
                    journal: current.journal, jobID: current.jobID)
                guard !Task.isCancelled, selection == current else { return }
                snapshot = latest
                if !["active", "not_started", "uninitialised"].contains(latest.status) {
                    selection = nil
                    return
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
