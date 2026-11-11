import SwiftUI
import AppKit

@MainActor
private final class ZoeOSLifecycle: NSObject, NSApplicationDelegate {
    weak var backend: BackendManager?

    func applicationWillTerminate(_ notification: Notification) {
        backend?.stop()
    }
}

@main
struct ZoeOSApp: App {
    @NSApplicationDelegateAdaptor(ZoeOSLifecycle.self) private var lifecycle
    @StateObject private var backend = BackendManager()

    var body: some Scene {
        WindowGroup("ZoeOS") {
            ContentView()
                .environmentObject(backend)
                .frame(minWidth: 960, minHeight: 640)
                .task {
                    lifecycle.backend = backend
                    await backend.ensureRunning()
                }
        }
        .defaultSize(width: 1280, height: 820)
    }
}
