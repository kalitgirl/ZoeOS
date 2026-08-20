import SwiftUI

@main
struct ZoeOSApp: App {
    @StateObject private var backend = BackendManager()

    var body: some Scene {
        WindowGroup("ZoeOS") {
            ContentView()
                .environmentObject(backend)
                .frame(minWidth: 960, minHeight: 640)
                .task { await backend.ensureRunning() }
        }
        .defaultSize(width: 1280, height: 820)
    }
}
