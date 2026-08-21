import SwiftUI
import AppKit

struct ContentView: View {
    @EnvironmentObject private var backend: BackendManager
    @State private var showZoePreview = false

    var body: some View {
        ZStack(alignment: .topTrailing) {
            ZoeWebView(url: backend.webURL)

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
                Button("Open in Browser") { NSWorkspace.shared.open(backend.webURL) }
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
