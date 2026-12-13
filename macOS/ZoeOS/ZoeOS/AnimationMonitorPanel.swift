import SwiftUI
import AppKit
import AVKit
import AVFoundation
import Dispatch
import CryptoKit
import ImageIO

struct AnimationMonitorPanel: View {
    let ownerURL: URL?
    @State private var managed = false
    @State private var prepareRequest = false
    @State private var reviewPrepared = false
    @State private var showHistory = false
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
            Toggle("Generation history", isOn: $showHistory).padding(12)
            if !showHistory {
                Toggle("Prepare animation request", isOn: $prepareRequest).padding(.horizontal, 12)
            }
            if !showHistory && !prepareRequest {
                Toggle("Owned queue controls", isOn: $managed).padding(.horizontal, 12)
            }
            if showHistory {
                AnimationHistoryPanel(ownerURL: ownerURL).id(ownerURL)
            } else if prepareRequest {
                Toggle("Review host-prepared jobs", isOn: $reviewPrepared).padding(.horizontal, 12)
                if reviewPrepared {
                    PreparedSubmissionPanel(ownerURL: ownerURL).id(ownerURL)
                } else {
                    AnimationRequestPreparationPanel(ownerURL: ownerURL).id(ownerURL)
                }
            } else if managed {
                ManagedAnimationControlPanel(ownerURL: ownerURL)
                    .id(ownerURL)
            } else {
                readOnlyPanel
            }
        }
        .frame(width: 300)
        .onChange(of: showHistory) { _ in selection = nil }
        .onChange(of: managed) { _ in selection = nil }
        .onChange(of: prepareRequest) { _ in selection = nil }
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
    @State private var preflight: AnimationLaunchPreflight?
    @State private var execution: AnimationManagedReceipt?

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
            if let execution {
                Text("Launch \(execution.jobID): " + (execution.outcome ?? (execution.cancellationRequested ? "Cancellation requested" : "Accepted; checking and executing"))).font(.caption)
                if execution.status == "accepted" && !execution.cancellationRequested {
                    Button("Cancel managed launch", role: .destructive) {
                        pending = Pending(command: .cancelManagedLaunch(jobID: execution.jobID, launchID: execution.launchID), label: "Request cancellation of this launch?")
                        confirming = true
                    }.disabled(!available || busy)
                }
            }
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
                                Button("Review hardware preflight") {
                                    pending = Pending(command: .launchPreflight(jobID: job.jobID), label: "Probe local hardware for \(job.jobID)? No model will load.")
                                    confirming = true
                                }.disabled(!available || busy)
                                if let report = preflight, report.jobID == job.jobID, report.status == "preflight_passed" {
                                    Button("Start Generation") {
                                        pending = Pending(command: .startGeneration(jobID: job.jobID, approvalSHA256: report.approvalSHA256), label: "Load the reviewed local model and start \(job.jobID)?")
                                        confirming = true
                                    }.disabled(!available || busy || execution?.status == "accepted")
                                }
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
                        let receipt = try await client.managedStatus()
                        guard !Task.isCancelled else { return }
                        if !busy { jobs = snapshot.jobs; execution = receipt; available = true }
                    } catch {
                        guard !Task.isCancelled else { return }
                        available = false
                        jobs = []
                        preflight = nil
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
            if case let .launchPreflight(jobID) = item.command {
                let report = try await client.launchPreflight(jobID: jobID, approved: true)
                preflight = report.status == "preflight_passed" ? report : nil
                message = report.status == "preflight_passed" ? "Preflight passed. Confirm Start Generation within two minutes." : "Preflight blocked: " + report.reasons.joined(separator: ", ")
            } else if case let .startGeneration(jobID, digest) = item.command {
                guard let report = preflight, report.jobID == jobID, report.approvalSHA256 == digest else { return }
                preflight = nil
                execution = try await client.startGeneration(report, approved: true)
                message = "Launch accepted. Awaiting execution status."
            } else {
                _ = try await client.send(item.command)
                message = "Request accepted. Checking job state…"
            }
            let snapshot = try await client.ownedQueue()
            jobs = snapshot.jobs
            execution = try await client.managedStatus()
            available = true
        } catch {
            message = "Control result unavailable. Refreshing before another request."
            available = false
            jobs = []
            preflight = nil
        }
    }
}

private struct AnimationRequestPreparationPanel: View {
    let ownerURL: URL?
    @State private var catalogue: AnimationProfileCatalogue?
    @State private var selectedID = ""
    @State private var image: URL?
    @State private var video: URL?
    @State private var prompt = ""
    @State private var draft: AnimationRequestDraft?
    @State private var confirmHandover = false
    @State private var message: String?
    @State private var loading = false

    private var selected: AnimationApprovedProfile? {
        catalogue?.profiles.first { $0.profileID == selectedID }
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 12) {
                Text("Prepare animation request").font(.headline)
                Text("Prepare private local media for host review. Submission and model loading remain separate.")
                    .font(.caption).foregroundStyle(.secondary)
                Button("Refresh approved profiles") { Task { await refresh() } }.disabled(loading)
                if let catalogue {
                    if catalogue.legacyProfilesPresent {
                        Text("Some older approvals require explicit metadata reapproval.").font(.caption)
                    }
                    if catalogue.truncated { Text("Showing first 100 profiles.").font(.caption) }
                    if catalogue.profiles.isEmpty { Text("No approved profiles available.").font(.caption) }
                    Picker("Profile", selection: $selectedID) {
                        Text("Choose a profile").tag("")
                        ForEach(catalogue.profiles) { profile in Text(profile.profileID).tag(profile.profileID) }
                    }
                }
                if let selected {
                    LabeledContent("Model preset", value: selected.preset.capitalized)
                    LabeledContent("Resolution", value: "\(selected.width) × \(selected.height)")
                    LabeledContent("Frames / FPS", value: "\(selected.frames) / \(selected.fps)")
                    LabeledContent("Steps", value: String(selected.steps))
                    LabeledContent("Runtime", value: "\(selected.backend.uppercased()) · \(selected.precision.uppercased())")
                }
                Button("Choose reference image…") { image = chooseMedia(extensions: ["png", "jpg", "jpeg", "webp"]) ?? image }
                if let image { Text(image.lastPathComponent).font(.caption).lineLimit(2) }
                Button("Choose driving video…") { video = chooseMedia(extensions: ["mp4", "mov", "mkv", "webm"]) ?? video }
                if let video { Text(video.lastPathComponent).font(.caption).lineLimit(2) }
                Text("Animation instructions").font(.caption)
                TextEditor(text: $prompt).frame(minHeight: 80).border(Color.secondary.opacity(0.3))
                Button("Review local draft") { reviewDraft() }
                    .disabled(loading || selected == nil || image == nil || video == nil || prompt.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                if let draft {
                    Divider()
                    Text("Draft reviewed locally").font(.headline)
                    Text(draft.profile.profileID)
                    Text(draft.referenceImage.lastPathComponent).font(.caption)
                    Text(draft.drivingVideo.lastPathComponent).font(.caption)
                    Text(draft.prompt).font(.caption)
                    Text("Not queued or approved for generation.").font(.caption).foregroundStyle(.secondary)
                    Button("Prepare private media copies") { confirmHandover = true }.disabled(loading)
                }
                if let message { Text(message).font(.caption).foregroundStyle(.secondary) }
            }.padding(12)
        }
        .task { await refresh() }
        .confirmationDialog("Copy selected media to the private queue?", isPresented: $confirmHandover, titleVisibility: .visible, presenting: draft) { item in
            Button("Prepare copies") { Task { await handover(item) } }
            Button("Cancel", role: .cancel) { }
        } message: { _ in
            Text("The host will retain private copies for review. No generation will start.")
        }
        .onChange(of: selectedID) { _ in draft = nil }
        .onChange(of: image) { _ in draft = nil }
        .onChange(of: video) { _ in draft = nil }
        .onChange(of: prompt) { _ in draft = nil }
    }

    @MainActor private func refresh() async {
        guard !loading else { return }
        loading = true
        defer { loading = false }
        catalogue = nil
        selectedID = ""
        draft = nil
        message = nil
        do {
            guard let ownerURL else { throw AnimationMonitorError.unavailable }
            let client = try AnimationControlClient(ownerURL: ownerURL)
            let result = try await client.profiles()
            guard !Task.isCancelled else { return }
            catalogue = result
        } catch {
            message = "Approved profile catalogue unavailable."
        }
    }

    @MainActor private func chooseMedia(extensions: Set<String>) -> URL? {
        let panel = NSOpenPanel()
        panel.canChooseFiles = true
        panel.canChooseDirectories = false
        panel.allowsMultipleSelection = false
        guard panel.runModal() == .OK, let url = panel.url else { return nil }
        guard extensions.contains(url.pathExtension.lowercased()) else {
            message = "Unsupported media extension."
            return nil
        }
        message = nil
        return url
    }

    @MainActor private func handover(_ item: AnimationRequestDraft) async {
        guard !loading, draft == item, let ownerURL else { return }
        loading = true
        defer { loading = false }
        do {
            let review = try await AnimationControlClient(ownerURL: ownerURL).handover(item, approved: true)
            message = "Prepared \(review.jobID). Open Review host-prepared jobs to inspect and queue it."
            draft = nil
        } catch {
            message = "Preparation outcome unavailable. Check host-prepared reviews before retrying."
        }
    }

    private func reviewDraft() {
        draft = nil
        guard let selected, let image, let video else { return }
        do {
            draft = try AnimationRequestDraft(profile: selected, referenceImage: image, drivingVideo: video, prompt: prompt)
            message = nil
        } catch {
            message = "Select valid local media and instructions of at most 4096 UTF-8 bytes."
        }
    }
}

private struct PreparedSubmissionPanel: View {
    let ownerURL: URL?
    @State private var reviews: [AnimationPreparedReview] = []
    @State private var detail: AnimationPreparedDetail?
    @State private var receipt: AnimationQueuedReceipt?
    @State private var message: String?
    @State private var busy = false
    @State private var confirming = false

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 12) {
                Text("Host-prepared submissions").font(.headline)
                Text("Review the host's staged media fingerprints and instructions before queuing. No model will start.").font(.caption)
                Button("Refresh reviews") { Task { await refresh() } }.disabled(busy)
                if reviews.isEmpty { Text("No prepared reviews available.").font(.caption) }
                ForEach(reviews, id: \.ticket) { review in
                    Button("Review \(review.jobID) · \(review.profileID)") { Task { await inspect(review) } }.disabled(busy)
                }
                if let detail {
                    Divider()
                    Text(detail.review.jobID).font(.headline)
                    LabeledContent("Profile", value: detail.review.profileID)
                    Text("Reference SHA-256 (\(detail.review.referenceBytes) bytes)").font(.caption)
                    Text(detail.review.referenceSHA256).font(.caption.monospaced()).textSelection(.enabled)
                    Text("Driving video SHA-256 (\(detail.review.drivingBytes) bytes)").font(.caption)
                    Text(detail.review.drivingSHA256).font(.caption.monospaced()).textSelection(.enabled)
                    Text("Animation instructions").font(.caption)
                    Text(detail.prompt).textSelection(.enabled)
                    Button("Approve and queue") { confirming = true }.disabled(busy)
                }
                if let receipt { Text("Queued: \(receipt.jobID). Generation not started.").font(.caption) }
                if let message { Text(message).font(.caption) }
            }.padding(12)
        }
        .task { await refresh() }
        .confirmationDialog("Queue this reviewed animation?", isPresented: $confirming, titleVisibility: .visible, presenting: detail) { item in
            Button("Confirm submission") { Task { await submit(item) } }
            Button("Cancel", role: .cancel) { }
        } message: { item in
            Text("Submit \(item.review.jobID) using \(item.review.profileID). This does not approve model loading.")
        }
    }

    @MainActor private func refresh() async {
        guard !busy else { return }
        busy = true
        defer { busy = false }
        detail = nil
        reviews = []
        message = nil
        do {
            guard let ownerURL else { throw AnimationMonitorError.unavailable }
            let client = try AnimationControlClient(ownerURL: ownerURL)
            reviews = try await client.preparedMedia().reviews
        } catch { message = "Host-prepared reviews unavailable." }
    }

    @MainActor private func inspect(_ review: AnimationPreparedReview) async {
        guard !busy else { return }
        busy = true
        defer { busy = false }
        detail = nil
        message = nil
        do {
            guard let ownerURL else { throw AnimationMonitorError.unavailable }
            detail = try await AnimationControlClient(ownerURL: ownerURL).preparedDetail(review)
        } catch { message = "Review changed or unavailable. Refresh before submitting." }
    }

    @MainActor private func submit(_ item: AnimationPreparedDetail) async {
        guard !busy, detail?.review == item.review else { return }
        busy = true
        defer { busy = false }
        detail = nil
        reviews = []
        receipt = nil
        message = nil
        do {
            guard let ownerURL else { throw AnimationMonitorError.unavailable }
            let client = try AnimationControlClient(ownerURL: ownerURL)
            receipt = try await client.submitPrepared(item.review, approved: true)
        } catch { message = "Submission outcome unavailable. Inspect the owned queue before trying again." }
    }
}

// ZAS-LTX-118: ephemeral, content-addressed preview cache.
private struct AnimationPreviewKey: Hashable {
    let digest: String
    let bytes: Int64
    let format: String
}

private struct AnimationPreviewCache<Value> {
    private(set) var entries: [AnimationPreviewKey: Value] = [:]
    private var order: [AnimationPreviewKey] = []
    let capacity: Int
    private(set) var activeCapacity: Int

    init(capacity: Int = 8) {
        self.capacity = max(1, min(8, capacity))
        self.activeCapacity = self.capacity
    }

    mutating func setActiveCapacity(_ limit: Int) {
        activeCapacity = max(0, min(capacity, limit))
        trim()
    }

    private mutating func trim() {
        while order.count > activeCapacity {
            entries.removeValue(forKey: order.removeFirst())
        }
    }

    mutating func value(for key: AnimationPreviewKey) -> Value? {
        guard let value = entries[key] else { return nil }
        order.removeAll { $0 == key }
        order.append(key)
        return value
    }

    mutating func insert(_ value: Value, for key: AnimationPreviewKey) {
        order.removeAll { $0 == key }
        entries[key] = value
        order.append(key)
        trim()
    }

    mutating func clear() {
        entries.removeAll()
        order.removeAll()
    }
}

private struct AnimationDecodedPreview {
    var duration: Double?
    var width: Int?
    var height: Int?
    var nominalFPS: Double?
    var embeddedCreationDate: Date?
    var thumbnail: NSImage?
}

@MainActor
private func joinCancelledPreview(_ pending: Task<Void, Never>?, cancelDecoder: () -> Void) async {
    pending?.cancel()
    cancelDecoder()
    await pending?.value
}

private func animationSaveSessionIsCurrent(lease: String, currentLease: String?,
                                           epoch: UUID, currentEpoch: UUID,
                                           visible: Bool, uncertain: Bool, cancelled: Bool) -> Bool {
    visible && !uncertain && !cancelled && lease == currentLease && epoch == currentEpoch
}

private struct AnimationHistoryPanel: View {
    let ownerURL: URL?
    @State private var page: AnimationLibraryPage?
    @State private var catalogue: AnimationCatalogueInventory?
    @State private var removal: AnimationCatalogueEntry?
    @State private var confirmRemoval = false
    @State private var sortCompletion = false
    @State private var submittedQuery = ""
    @State private var submittedCompletedOnly = true
    @State private var search = ""
    @State private var completedOnly = true
    @State private var decodedPreview: AnimationDecodedPreview?
    @State private var previewLoading = false
    @State private var previewTask: Task<Void, Never>?
    @State private var previewAsset: AVURLAsset?
    @State private var previewGenerator: AVAssetImageGenerator?
    @State private var previewCache = AnimationPreviewCache<AnimationDecodedPreview>()
    @State private var memoryPressureSource: DispatchSourceMemoryPressure?
    @State private var memoryPressureEpoch = UUID()
    @State private var presentationEpoch = UUID()
    @State private var releaseUncertain = false
    @State private var cache: AnimationPlaybackCache?
    @State private var video: AnimationVerifiedVideo?
    @State private var player: AVPlayer?
    @State private var busy = false
    @State private var visible = false
    @State private var message: String?

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 12) {
                Text("Animation library").font(.headline)
                Text("Recorded job states; select a completed animation to verify its output.").font(.caption)
                TextField("Search ID, status or requested settings", text: $search)
                    .textFieldStyle(.roundedBorder)
                    .disabled(busy || video != nil)
                Toggle("Completed animations only", isOn: $completedOnly).disabled(busy || video != nil)
                Button("Search library / refresh") { Task { await load(nil) } }.disabled(busy || video != nil || search.unicodeScalars.count > 256)
                Button("Inspect playback cache") { Task { await inspectCache() } }.disabled(busy)
                Button("Inspect saved previews") { Task { await inspectCatalogue() } }.disabled(busy)
                cataloguePanel
                if let cache {
                    Text("Playback copies: \(cache.count) / \(cache.maxCopies)").font(.caption)
                    Text(ByteCountFormatter.string(fromByteCount: cache.totalBytes, countStyle: .file) + " retained").font(.caption)
                    Text("Outstanding playback leases: \(cache.activeLeases)").font(.caption)
                    Text("Automatic cleanup disabled. Stop all viewers before trusted-host cleanup.").font(.caption)
                }
                if let page {
                    Text("Results for: " + (submittedQuery.isEmpty ? "All jobs" : submittedQuery)).font(.caption)
                    Text("\(page.items.count) matches · \(page.scannedCount) records scanned on this page").font(.caption)
                    if page.items.isEmpty {
                        Text(page.nextBeforeSeq == nil ? "No matches in this final block." : "No matches in this block; continue searching older records.").font(.caption)
                    }
                    Toggle("Sort this page by completion time", isOn: $sortCompletion)
                    ForEach(sortedItems(page.items)) { item in
                        VStack(alignment: .leading, spacing: 6) {
                            Text(item.jobID).font(.headline)
                            Text(item.recordedStatus.replacingOccurrences(of: "_", with: " ").capitalized).font(.caption)
                            if let stamp = item.completedUnixNS {
                                Text("Recorded completion: " + Date(timeIntervalSince1970: Double(stamp) / 1e9)
                                    .formatted(date: .abbreviated, time: .shortened)).font(.caption)
                            } else if item.artifactCandidate {
                                Text("Completion time not recorded").font(.caption)
                            }
                            let settings = item.requestedMetadata
                            if let adapter = settings.adapter { Text("Requested adapter: " + adapter).font(.caption) }
                            if let revision = settings.modelRevision { Text("Requested revision: " + revision).font(.caption).lineLimit(2).textSelection(.enabled) }
                            if let width = settings.width, let height = settings.height {
                                Text("Requested size: \(width) × \(height)").font(.caption)
                            }
                            if let frames = settings.frames { Text("Requested frames: \(frames)").font(.caption) }
                            if item.artifactCandidate {
                                Button("Prepare verified playback copy") { Task { await viewVideo(item.jobID) } }.disabled(busy || video != nil)
                            }
                        }
                        Divider()
                    }
                    if let next = page.nextBeforeSeq {
                        Button("Continue search through older records") { Task { await load(next) } }
                            .disabled(busy || video != nil || search != submittedQuery || completedOnly != submittedCompletedOnly)
                    } else {
                        Text("End of search.").font(.caption)
                    }
                    Text("Requested settings are queue records, not decoded video measurements.").font(.caption)
                }
                if let video {
                    Text(video.jobID).font(.headline)
                    LabeledContent("Format", value: video.format.uppercased())
                    LabeledContent("Verified size", value: ByteCountFormatter.string(fromByteCount: video.artifactBytes, countStyle: .file))
                    if let duration = decodedPreview?.duration {
                        LabeledContent("Decoded duration", value: String(format: "%.2f s", duration))
                    }
                    if let width = decodedPreview?.width, let height = decodedPreview?.height {
                        LabeledContent("Display resolution", value: "\(width) × \(height)")
                    }
                    if let fps = decodedPreview?.nominalFPS {
                        LabeledContent("Nominal frame rate", value: String(format: "%.2f fps", fps))
                    }
                    if let date = decodedPreview?.embeddedCreationDate {
                        LabeledContent("Embedded creation date", value: date.formatted(date: .abbreviated, time: .shortened))
                    }
                    if let thumbnail = decodedPreview?.thumbnail {
                        Image(nsImage: thumbnail).resizable().scaledToFit().frame(maxHeight: 140)
                            .accessibilityLabel("Preview frame of selected animation")
                    } else if video.format == "mp4" {
                        if previewLoading {
                            ProgressView("Loading preview…").controlSize(.small)
                            Button("Cancel preview loading") { cancelPreview() }.disabled(busy)
                        } else {
                            Text("Thumbnail unavailable or not decoded.").font(.caption)
                            Button("Retry preview loading") { retryPreview(video) }
                                .disabled(busy || releaseUncertain || player == nil ||
                                          previewTask != nil || previewCache.activeCapacity == 0)
                        }
                    }
                    if let player { VideoPlayer(player: player).frame(minHeight: 160) }
                    Text("Verified private playback copy; continuous integrity is not guaranteed.").font(.caption)
                    Button("Save verified video as…") { Task { await saveVideo(video) } }.disabled(busy || releaseUncertain)
                    Button(releaseUncertain ? "Retry stopped-playback release" : "Stop playback and release copy") {
                        Task { await stopPlayback() }
                    }.disabled(busy)
                    if releaseUncertain {
                        Button("Check uncertain release") { Task { await reconcileRelease() } }.disabled(busy)
                    }
                    Text(video.artifactSHA256).font(.caption.monospaced()).textSelection(.enabled)
                }
                if let message { Text(message).font(.caption) }
            }.padding(12)
        }
        .confirmationDialog("Remove only this saved preview?", isPresented: $confirmRemoval,
                            titleVisibility: .visible, presenting: removal) { entry in
            Button("Remove derived preview", role: .destructive) { Task { await removePreview(entry) } }
            Button("Cancel", role: .cancel) { removal = nil }
        } message: { _ in
            Text("The original video, playback copy and playback lease will be preserved.")
        }
        .task { visible = true; startMemoryPressureMonitor(); await load(nil) }
        .onDisappear {
            visible = false
            presentationEpoch = UUID()
            memoryPressureEpoch = UUID()
            memoryPressureSource?.cancel()
            memoryPressureSource = nil
            cancelPreview()
            player?.pause(); player?.replaceCurrentItem(with: nil); player = nil
            decodedPreview = nil
            previewCache.clear()
        }
    }

    @MainActor private func startMemoryPressureMonitor() {
        guard memoryPressureSource == nil else { return }
        let epoch = UUID()
        memoryPressureEpoch = epoch
        let source = DispatchSource.makeMemoryPressureSource(eventMask: [.normal, .warning, .critical], queue: .main)
        source.setEventHandler { [weak source] in
            guard let pressure = source?.data else { return }
            Task { @MainActor in
                guard visible, memoryPressureSource != nil, memoryPressureEpoch == epoch else { return }
                if pressure.contains(.critical) {
                    previewCache.setActiveCapacity(0)
                    decodedPreview = nil
                    cancelPreview()
                    message = "Memory pressure: optional previews cleared; playback retained."
                } else if pressure.contains(.warning) {
                    previewCache.setActiveCapacity(2)
                } else if pressure.contains(.normal) {
                    previewCache.setActiveCapacity(previewCache.capacity)
                }
            }
        }
        memoryPressureSource = source
        source.resume()
    }

    private func sortedItems(_ items: [AnimationLibraryItem]) -> [AnimationLibraryItem] {
        guard sortCompletion else { return items }
        return items.enumerated().sorted { left, right in
            let a = left.element.completedUnixNS ?? 0
            let b = right.element.completedUnixNS ?? 0
            return a == b ? left.offset < right.offset : a > b
        }.map(\.element)
    }

    @ViewBuilder private var cataloguePanel: some View {
        if let catalogue {
            Text("Saved previews: \(catalogue.count) / \(catalogue.maxEntries)").font(.caption)
            Text("Stored payload: \(catalogue.payloadBytes) / \(catalogue.maxPayloadBytes) bytes").font(.caption)
            Text("Database overhead excluded. Video integrity is checked separately.").font(.caption)
            ForEach(catalogue.entries) { entry in
                VStack(alignment: .leading, spacing: 4) {
                    Text(String(entry.digest.prefix(12))).font(.caption.monospaced())
                    Text(entry.payloadIntegrityValid ? "Payload checksum valid" : "Payload requires review").font(.caption)
                    Button("Remove saved preview…") {
                        removal = entry
                        confirmRemoval = true
                    }.disabled(busy || video != nil)
                }
            }
        }
    }

    @MainActor private func inspectCatalogue() async {
        guard !busy else { return }
        busy = true
        defer { busy = false }
        catalogue = nil
        do {
            guard let ownerURL else { throw AnimationMonitorError.unavailable }
            catalogue = try await AnimationControlClient(ownerURL: ownerURL).inspectPreviewCatalogue()
        } catch { message = "Saved preview inventory unavailable." }
    }

    @MainActor private func removePreview(_ entry: AnimationCatalogueEntry) async {
        guard !busy, video == nil, let reviewed = catalogue else { return }
        busy = true
        defer { busy = false; removal = nil }
        catalogue = nil
        do {
            guard let ownerURL else { throw AnimationMonitorError.unavailable }
            let client = try AnimationControlClient(ownerURL: ownerURL)
            try await client.removeCataloguePreview(entry: entry, inventory: reviewed, approved: true)
            previewCache.clear()
            message = "Saved preview removed. Original video and playback copies retained."
            catalogue = try? await client.inspectPreviewCatalogue()
        } catch {
            previewCache.clear()
            // A lost response does not imply the database transaction failed.
            if let ownerURL, let client = try? AnimationControlClient(ownerURL: ownerURL),
               let refreshed = try? await client.inspectPreviewCatalogue() {
                catalogue = refreshed
                if refreshed.entries.contains(where: { $0.id == entry.id }) {
                    message = "Saved preview still present. Review the refreshed catalogue before retrying."
                } else {
                    message = "Removal reconciled: the selected saved preview is absent."
                }
            } else {
                message = "Removal outcome unknown. Inspect the catalogue before retrying."
            }
        }
    }

    @MainActor private func inspectCache() async {
        guard !busy else { return }
        busy = true
        defer { busy = false }
        cache = nil
        do {
            guard let ownerURL else { throw AnimationMonitorError.unavailable }
            cache = try await AnimationControlClient(ownerURL: ownerURL).playbackCache()
        } catch { message = "Playback cache inspection unavailable." }
    }

    @MainActor private func load(_ before: Int64?) async {
        guard !busy, video == nil else { return }
        busy = true
        defer { busy = false }
        player?.pause(); player = nil; video = nil; message = nil
        decodedPreview = nil
        do {
            guard let ownerURL else { throw AnimationMonitorError.unavailable }
            if before != nil && (before != page?.nextBeforeSeq || search != submittedQuery || completedOnly != submittedCompletedOnly) { return }
            let query = before == nil ? search : submittedQuery
            let filter = before == nil ? completedOnly : submittedCompletedOnly
            let result = try await AnimationControlClient(ownerURL: ownerURL).animationLibrary(query: query, completedOnly: filter, before: before)
            guard !Task.isCancelled else { return }
            submittedQuery = query
            submittedCompletedOnly = filter
            page = result
        } catch {
            message = "Animation library page unavailable. Previous results are retained."
        }
    }

    @MainActor private func saveVideo(_ selected: AnimationVerifiedVideo) async {
        guard !busy, !releaseUncertain, visible, let lease = selected.leaseID,
              video?.leaseID == lease, !Task.isCancelled else { return }
        // Reserve the session before entering AppKit's nested modal event loop.
        busy = true
        defer { busy = false }
        let epoch = presentationEpoch
        let panel = NSSavePanel()
        panel.nameFieldStringValue = selected.jobID + "." + selected.format
        panel.allowedFileTypes = [selected.format]
        panel.canCreateDirectories = true
        panel.message = "Choose a new file. Existing files will not be replaced."
        guard panel.runModal() == .OK, let destination = panel.url,
              animationSaveSessionIsCurrent(lease: lease, currentLease: video?.leaseID,
                  epoch: epoch, currentEpoch: presentationEpoch, visible: visible,
                  uncertain: releaseUncertain, cancelled: Task.isCancelled) else { return }
        do {
            let repository = try RuntimeLocator.locateRepository()
            let receipt = try await AnimationMonitorClient.exportVideo(repository: repository, video: selected, destination: destination, approved: true)
            message = "Verified export: " + URL(fileURLWithPath: receipt.path).lastPathComponent
        } catch {
            message = "Export rejected or outcome unavailable. Inspect the selected destination before retrying."
        }
    }

    @MainActor private func stopPlayback() async {
        guard !busy, let selected = video, let leaseID = selected.leaseID, let ownerURL else { return }
        busy = true
        defer { busy = false }
        player?.pause(); player?.replaceCurrentItem(with: nil); player = nil
        // Cancellation is a request, not proof that the decoder has stopped.
        // Join the exact task before acknowledging stopped playback to the host.
        await joinCancelledPreview(previewTask) { cancelPreview() }
        guard video?.leaseID == leaseID else { return }
        do {
            try await AnimationControlClient(ownerURL: ownerURL).releasePlayback(leaseID: leaseID, stopped: true)
            finishStoppedRelease("Playback lease released or already absent.")
        } catch {
            releaseUncertain = true
            await reconcileKnownStoppedLease(selected, ownerURL: ownerURL)
        }
    }

    @MainActor private func finishStoppedRelease(_ text: String) {
        video = nil; cache = nil; decodedPreview = nil
        releaseUncertain = false
        message = text
    }

    @MainActor private func reconcileRelease() async {
        guard !busy, releaseUncertain, player == nil, previewTask == nil,
              let selected = video, let ownerURL else { return }
        busy = true
        defer { busy = false }
        await reconcileKnownStoppedLease(selected, ownerURL: ownerURL)
    }

    @MainActor private func reconcileKnownStoppedLease(_ selected: AnimationVerifiedVideo, ownerURL: URL) async {
        guard player == nil, previewTask == nil, video?.leaseID == selected.leaseID else { return }
        do {
            let active = try await AnimationControlClient(ownerURL: ownerURL).inspectPlaybackLease(video: selected)
            guard video?.leaseID == selected.leaseID else { return }
            if active {
                message = "Lease still active. Playback is stopped locally; retry the release explicitly."
            } else {
                finishStoppedRelease("Release reconciled: the selected lease is absent.")
            }
        } catch {
            message = "Release outcome unknown. Retained for review; no automatic cleanup."
        }
    }

    @MainActor private func viewVideo(_ jobID: String) async {
        guard !busy, video == nil else { return }
        busy = true
        defer { busy = false }
        player?.pause(); player = nil; video = nil; message = nil
        decodedPreview = nil
        do {
            guard let ownerURL else { throw AnimationMonitorError.unavailable }
            let acquisition = try await AnimationControlClient(ownerURL: ownerURL).acquirePlaybackWithPreview(jobID: jobID)
            let result = acquisition.video
            video = result
            releaseUncertain = false
            cache = nil
            guard visible, !Task.isCancelled else { return }
            let url = try result.localURL()
            if result.format == "mp4" {
                player = AVPlayer(url: url)
                startPreview(url: url, selected: result, saved: acquisition.savedPreview)
            } else { message = "WebM verified; native playback is not enabled for this format." }
        } catch { message = "Video missing, changed or not available for verified playback." }
    }

    // One preview task per selected lease; never run a new decoder until the old one is joined.
    @MainActor private func startPreview(url: URL, selected: AnimationVerifiedVideo, saved: AnimationStoredPreview?) {
        guard previewTask == nil, previewCache.activeCapacity > 0,
              let leaseID = selected.leaseID, previewIsCurrent(leaseID) else { return }
        previewLoading = true
        previewTask = Task { @MainActor in
            defer {
                previewAsset = nil
                previewGenerator = nil
                previewLoading = false
                previewTask = nil
            }
            await loadPreview(url: url, selected: selected, saved: saved)
        }
    }

    @MainActor private func retryPreview(_ selected: AnimationVerifiedVideo) {
        guard !busy, !releaseUncertain, player != nil, previewTask == nil,
              selected.format == "mp4", video?.leaseID == selected.leaseID,
              let url = try? selected.localURL() else { return }
        startPreview(url: url, selected: selected, saved: nil)
    }

    @MainActor private func cancelPreview() {
        previewTask?.cancel()
        previewGenerator?.cancelAllCGImageGeneration()
        previewAsset?.cancelLoading()
    }

    // A cache hit is allowed only after a fresh verified playback acquisition.
    // Embedded dates are container metadata, not proof of generation time.
    @MainActor private func loadPreview(url: URL, selected: AnimationVerifiedVideo, saved: AnimationStoredPreview?) async {
        guard let leaseID = selected.leaseID, previewIsCurrent(leaseID) else { return }
        let key = AnimationPreviewKey(digest: selected.artifactSHA256,
                                      bytes: selected.artifactBytes, format: selected.format)
        if let existing = previewCache.value(for: key) {
            decodedPreview = existing
            return
        }
        if let saved, let recovered = decodeStoredPreview(saved) {
            guard previewIsCurrent(leaseID) else { return }
            previewCache.insert(recovered, for: key)
            decodedPreview = recovered
            return
        }
        guard previewIsCurrent(leaseID) else { return }
        let asset = AVURLAsset(url: url)
        previewAsset = asset
        var preview = AnimationDecodedPreview()
        if let duration = try? await asset.load(.duration) {
            let seconds = CMTimeGetSeconds(duration)
            if seconds.isFinite && seconds > 0 { preview.duration = seconds }
        }
        guard previewIsCurrent(leaseID) else { return }
        if let track = try? await asset.loadTracks(withMediaType: .video).first {
            if let size = try? await track.load(.naturalSize), previewIsCurrent(leaseID),
               let transform = try? await track.load(.preferredTransform) {
                let display = CGRect(origin: .zero, size: size).applying(transform).standardized
                let width = display.width.rounded(), height = display.height.rounded()
                if width.isFinite && height.isFinite && width >= 1 && height >= 1 &&
                    width <= 1000000 && height <= 1000000 {
                    preview.width = Int(width)
                    preview.height = Int(height)
                }
            }
            guard previewIsCurrent(leaseID) else { return }
            if let fps = try? await track.load(.nominalFrameRate), fps.isFinite && fps > 0 {
                preview.nominalFPS = Double(fps)
            }
        }
        guard previewIsCurrent(leaseID) else { return }
        if let creation = try? await asset.load(.creationDate),
           let date = try? await creation.load(.dateValue) {
            preview.embeddedCreationDate = date
        }
        guard previewIsCurrent(leaseID) else { return }
        let generator = AVAssetImageGenerator(asset: asset)
        generator.appliesPreferredTrackTransform = true
        generator.maximumSize = CGSize(width: 320, height: 180)
        previewGenerator = generator
        var encoded: Data?
        if let frame = try? await generator.image(at: .zero),
           previewIsCurrent(leaseID), frame.image.width <= 320, frame.image.height <= 180 {
            preview.thumbnail = NSImage(cgImage: frame.image, size: .zero)
            let bitmap = NSBitmapImageRep(cgImage: frame.image)
            for quality in [0.65, 0.4, 0.2] {
                if let data = bitmap.representation(using: .jpeg, properties: [.compressionFactor: quality]),
                   data.count <= 16000 {
                    encoded = data
                    break
                }
            }
        }
        guard previewIsCurrent(leaseID) else { return }
        decodedPreview = preview
        // Failed or partial thumbnail decodes can be retried on the next selection.
        if preview.thumbnail != nil { previewCache.insert(preview, for: key) }
        if let encoded, let ownerURL, let client = try? AnimationControlClient(ownerURL: ownerURL) {
            let date = preview.embeddedCreationDate?.timeIntervalSince1970
            let stored = AnimationStoredPreview(duration: preview.duration, width: preview.width,
                height: preview.height, nominalFPS: preview.nominalFPS,
                embeddedCreationSeconds: date.flatMap { $0 > 0 && $0 <= 253402300799 ? $0 : nil },
                jpeg: encoded.base64EncodedString(), thumbnailSHA256: previewDigest(encoded))
            if stored.valid, previewIsCurrent(leaseID) {
                // Catalogue errors or capacity exhaustion do not block playback.
                _ = try? await client.previewCatalogue(video: selected, storing: stored)
            }
        }
    }

    private func previewDigest(_ data: Data) -> String {
        SHA256.hash(data: data).map { String(format: "%02x", Int($0)) }.joined()
    }

    private func decodeStoredPreview(_ stored: AnimationStoredPreview) -> AnimationDecodedPreview? {
        guard stored.valid, let data = Data(base64Encoded: stored.jpeg), (4...16000).contains(data.count),
              previewDigest(data) == stored.thumbnailSHA256,
              let source = CGImageSourceCreateWithData(data as CFData, nil),
              CGImageSourceGetType(source) as String? == "public.jpeg", CGImageSourceGetCount(source) == 1,
              let properties = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any],
              let width = properties[kCGImagePropertyPixelWidth] as? Int,
              let height = properties[kCGImagePropertyPixelHeight] as? Int,
              (1...320).contains(width), (1...180).contains(height),
              let image = CGImageSourceCreateImageAtIndex(source, 0, nil),
              image.width == width, image.height == height else { return nil }
        return AnimationDecodedPreview(duration: stored.duration, width: stored.width,
            height: stored.height, nominalFPS: stored.nominalFPS,
            embeddedCreationDate: stored.embeddedCreationSeconds.map { Date(timeIntervalSince1970: $0) },
            thumbnail: NSImage(cgImage: image, size: .zero))
    }

    private func previewIsCurrent(_ leaseID: String) -> Bool {
        visible && !Task.isCancelled && video?.leaseID == leaseID
    }
}
