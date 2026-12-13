import SwiftUI
import AppKit

struct ContentView: View {
    @EnvironmentObject private var backend: BackendManager
    @State private var showZoePreview = false
    @State private var showRigDevelopment = false
    @StateObject private var rigLink = ZoeRigLiveLink()

    var body: some View {
        HStack(spacing: 0) {
        ZStack(alignment: .topTrailing) {
            if let url = backend.webURL {
                ZoeWebView(url: url, rigLink: rigLink)
                    .overlay {
                        if rigLink.overlayMode {
                            ZoeRigOverlayRenderer(link: rigLink)
                        }
                    }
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
            if showRigDevelopment && !rigLink.overlayMode {
                Divider()
                ZoeRigDevelopmentPreview(link: rigLink)
                    .frame(minWidth: 380, idealWidth: 520, maxWidth: 650)
            }
        }
        .toolbar {
            ToolbarItemGroup {
                Button("Preview Zoe") { showZoePreview = true }
                Button(showRigDevelopment ? "Hide Rig Lab" : "Rig Lab v12.93") {
                    rigLink.setOverlayMode(false)
                    showRigDevelopment.toggle()
                }
                Button(rigLink.overlayMode ? "Stop Zoe overlay trial" : "Zoe overlay trial") {
                    showRigDevelopment = false
                    rigLink.setOverlayMode(!rigLink.overlayMode)
                }
                .disabled(rigLink.surfaceBusy || backend.webURL == nil)
                if rigLink.overlayMode { Text(rigLink.overlayStatus).font(.caption) }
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
