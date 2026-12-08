import SwiftUI
import AppKit

struct AnimationMonitorPanel: View {
    let ownerURL: URL?
    @State private var managed = false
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
        VStack(spacing: 0) {
            Toggle("Owned queue controls", isOn: $managed)
                .padding(12)
            if managed {
                ManagedAnimationControlPanel(ownerURL: ownerURL)
                    .id(ownerURL)
            } else {
                readOnlyPanel
            }
        }
        .frame(width: 300)
        .onChange(of: managed) { _ in selection = nil }
    }

    private var readOnlyPanel: some View {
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
                Button("Stop monitoring") { selection = nil }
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


private struct ManagedAnimationControlPanel: View {
    let ownerURL: URL?
    @State private var jobs: [AnimationJobSnapshot] = []
    @State private var available = false
    @State private var busy = false
    @State private var message: String?
    @State private var confirming = false
    @State private var pending: Pending?

    private struct Pending {
        let command: AnimationControlCommand
        let label: String
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text("Host-owned queue").font(.headline)
            Text("Controls only jobs attached to this ZoeOS session.")
                .font(.caption).foregroundStyle(.secondary)
            if !available { Text("Owned queue unavailable").font(.caption) }
            if let message { Text(message).font(.caption) }
            ScrollView {
                ForEach(jobs, id: \.jobID) { job in
                    VStack(alignment: .leading, spacing: 8) {
                        Text(job.jobID).font(.headline)
                        LabeledContent("Status", value: job.status == "cancelled" ? "Cancellation recorded" : job.status.replacingOccurrences(of: "_", with: " ").capitalized)
                        if job.cancellationRequested == true {
                            Text("Cancellation requested — awaiting terminal record").font(.caption)
                        } else if let attempt = job.attemptID {
                            Button("Cancel generation", role: .destructive) {
                                pending = Pending(command: .cancel(jobID: job.jobID, attemptID: attempt), label: "Cancel \(job.jobID)?")
                                confirming = true
                            }.disabled(!available || busy)
                        }
                        if let priority = job.priority {
                            LabeledContent("Priority", value: String(priority))
                            if job.status == "not_started", job.attemptID == nil, job.claimState == nil, job.batchState == nil {
                                HStack {
                                    Button("Lower") { choosePriority(job, priority, max(-100, priority - 5)) }
                                        .disabled(!available || busy || priority == -100)
                                    Button("Raise") { choosePriority(job, priority, min(100, priority + 5)) }
                                        .disabled(!available || busy || priority == 100)
                                }
                            }
                        }
                    }.padding(8)
                    Divider()
                }
            }
        }
        .padding(12)
        .confirmationDialog(pending?.label ?? "Confirm control", isPresented: $confirming, titleVisibility: .visible, presenting: pending) { item in
            Button("Confirm") { Task { await execute(item) } }
            Button("Cancel", role: .cancel) { }
        }
        .task(id: ownerURL) {
            guard let ownerURL, let client = try? AnimationControlClient(ownerURL: ownerURL) else { return }
            while !Task.isCancelled {
                if !busy {
                    do {
                        let snapshot = try await client.ownedQueue()
                        guard !Task.isCancelled else { return }
                        if !busy { jobs = snapshot.jobs; available = true }
                    } catch {
                        guard !Task.isCancelled else { return }
                        available = false
                        jobs = []
                    }
                }
                do { try await Task.sleep(for: .seconds(2)) } catch { return }
            }
        }
    }

    private func choosePriority(_ job: AnimationJobSnapshot, _ old: Int, _ new: Int) {
        pending = Pending(command: .priority(jobID: job.jobID, expected: old, new: new), label: "Change \(job.jobID) priority from \(old) to \(new)?")
        confirming = true
    }

    @MainActor private func execute(_ item: Pending) async {
        guard available, !busy, let ownerURL, let client = try? AnimationControlClient(ownerURL: ownerURL) else { return }
        busy = true
        defer { busy = false }
        do {
            _ = try await client.send(item.command)
            message = "Request accepted. Checking job state…"
            let snapshot = try await client.ownedQueue()
            jobs = snapshot.jobs
            available = true
        } catch {
            message = "Control result unavailable. Refreshing before another request."
            available = false
            jobs = []
        }
    }
}
