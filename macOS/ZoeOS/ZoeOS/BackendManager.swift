import Foundation

@MainActor
final class BackendManager: ObservableObject {
    enum State: Equatable { case idle, starting, running, failed(String) }

    @Published private(set) var state: State = .idle
    @Published var showError = false
    @Published private(set) var lastError: String?

    let webURL = URL(string: "http://127.0.0.1:8765")!
    private var process: Process?
    private var outputPipe: Pipe?

    var statusText: String {
        switch state {
        case .idle: return "Idle"
        case .starting: return "Starting ZoeOS…"
        case .running: return "ZoeOS online"
        case .failed: return "Backend error"
        }
    }

    func ensureRunning() async {
        if await isHealthy() { state = .running; return }
        await start()
    }

    func restart() async {
        stop()
        try? await Task.sleep(for: .milliseconds(350))
        await start()
    }

    func stop() {
        if let process, process.isRunning { process.terminate() }
        process = nil
        outputPipe = nil
        state = .idle
    }

    private func start() async {
        state = .starting
        do {
            let repo = try RuntimeLocator.locateRepository()
            let launcher = repo.appendingPathComponent("run_zoeos.py")
            let p = Process()
            p.executableURL = URL(fileURLWithPath: "/usr/bin/env")
            p.arguments = ["python3", launcher.path]
            p.currentDirectoryURL = repo
            var env = ProcessInfo.processInfo.environment
            env["PYTHONUNBUFFERED"] = "1"
            p.environment = env
            let pipe = Pipe()
            p.standardOutput = pipe
            p.standardError = pipe
            outputPipe = pipe
            try p.run()
            process = p

            for _ in 0..<40 {
                if await isHealthy() { state = .running; return }
                if !p.isRunning {
                    let data = pipe.fileHandleForReading.availableData
                    let text = String(data: data, encoding: .utf8) ?? "ZoeOS exited while starting."
                    throw BackendError.launchFailed(text)
                }
                try await Task.sleep(for: .milliseconds(250))
            }
            throw BackendError.timedOut
        } catch {
            let message = error.localizedDescription
            lastError = message
            state = .failed(message)
            showError = true
        }
    }

    private func isHealthy() async -> Bool {
        var request = URLRequest(url: URL(string: "http://127.0.0.1:8765/api/cognitive/health")!)
        request.timeoutInterval = 0.8
        do {
            let (_, response) = try await URLSession.shared.data(for: request)
            guard let http = response as? HTTPURLResponse else { return false }
            return (200..<500).contains(http.statusCode)
        } catch { return false }
    }
}

enum BackendError: LocalizedError {
    case timedOut
    case launchFailed(String)

    var errorDescription: String? {
        switch self {
        case .timedOut: return "ZoeOS did not become reachable on 127.0.0.1:8765."
        case .launchFailed(let details): return "ZoeOS failed to start. \(details)"
        }
    }
}
