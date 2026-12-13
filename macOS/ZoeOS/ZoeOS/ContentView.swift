import SwiftUI
import AppKit

struct ContentView: View {
    @EnvironmentObject private var backend: BackendManager
    @State private var showZoePreview = false
    @State private var showAnimationMonitor = false

    var body: some View {
        HStack(spacing: 0) {
            mainSurface
            if showAnimationMonitor {
                Divider()
                AnimationMonitorPanel(ownerURL: backend.webURL)
            }
        }
        .toolbar {
            ToolbarItemGroup {
                Button(showAnimationMonitor ? "Hide Animation Monitor" : "Animation Monitor") {
                    showAnimationMonitor.toggle()
                }
            }
        }
    }

    private var mainSurface: some View {
        ZStack(alignment: .topTrailing) {
            if let url = backend.webURL {
                ZoeWebView(url: url)
            } else {
                ProgressView(backend.statusText)
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
            }

            HStack(spacing: 8) {
                Circle().frame(width: 8, height: 8)
                Text(backend.statusText).font(.caption.weight(.semibold))
            }
            .padding(.horizontal, 11)
            .padding(.vertical, 7)
            .background(.ultraThinMaterial, in: Capsule())
            .padding(14)
        }
        .toolbar {
            ToolbarItemGroup {
                Button("Preview Zoe") { showZoePreview = true }
                Button("Restart ZoeOS") { Task { await backend.restart() } }
                Button("Open in Browser") {
                    if let url = backend.webURL { NSWorkspace.shared.open(url) }
                }.disabled(backend.webURL == nil)
            }
        }
        .sheet(isPresented: $showZoePreview) {
            CanonicalZoeAvatarPreview()
        }
        .alert("ZoeOS backend", isPresented: $backend.showError) {
            Button("OK", role: .cancel) { }
        } message: {
            Text(backend.lastError ?? "Unknown backend error")
        }
    }
}
