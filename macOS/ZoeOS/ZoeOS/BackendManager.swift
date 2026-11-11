import Foundation
import Combine

@MainActor
final class BackendManager: ObservableObject {
    enum State: Equatable { case idle, starting, running, failed(String) }

    @Published private(set) var state: State = .idle
    @Published var showError = false
    @Published private(set) var lastError: String?

    @Published private(set) var webURL: URL?
    private var process: Process?
    private var stoppingProcess: Process?
    private var outputPipe: Pipe?
    private var parentLease: Pipe?
    private var bootstrap = NativeBackendProtocol()

    var statusText: String {
        switch state {
        case .idle: return "Idle"
        case .starting: return "Starting ZoeOS…"
        case .running: return "ZoeOS online"
        case .failed: return "Backend error"
        }
    }

    func ensureRunning() async {
        if state == .starting || (process?.isRunning == true && webURL != nil) { return }
        await start()
    }

    func restart() async {
        if state == .starting { return }
        let previous = process ?? stoppingProcess
        stop()
        state = .starting
        lastError = nil
        showError = false
        // Python shuts down the ComfyUI/installer groups it owns before exit.
        // Wait for that cleanup before a new server can connect to their port.
        for _ in 0..<60 {
            guard state == .starting, process == nil else { return }
            if previous?.isRunning != true {
                await start()
                return
            }
            do {
                try await Task.sleep(for: .milliseconds(250))
            } catch {
                if state == .starting && process == nil { stop() }
                return
            }
        }
        guard state == .starting, process == nil else { return }
        let message = BackendError.shutdownTimedOut.localizedDescription
        lastError = message
        state = .failed(message)
        showError = true
    }

    func stop() {
        outputPipe?.fileHandleForReading.readabilityHandler = nil
        try? parentLease?.fileHandleForWriting.close()
        try? parentLease?.fileHandleForReading.close()
        parentLease = nil
        if let process, process.isRunning {
            process.terminate()
            stoppingProcess = process
        } else if stoppingProcess?.isRunning != true {
            stoppingProcess = nil
        }
        process = nil
        outputPipe = nil
        webURL = nil
        bootstrap = NativeBackendProtocol()
        state = .idle
    }

    private func start() async {
        stop()
        guard stoppingProcess?.isRunning != true else {
            let message = BackendError.shutdownTimedOut.localizedDescription
            lastError = message
            state = .failed(message)
            showError = true
            return
        }
        state = .starting
        lastError = nil
        showError = false
        var launched: Process?
        do {
            let repo = try RuntimeLocator.locateRepository()
            let launcher = repo.appendingPathComponent("run_zoeos.py")
            let p = Process()
            p.executableURL = URL(fileURLWithPath: "/usr/bin/env")
            // An OS-assigned private port avoids adopting another process on 8765.
            p.arguments = ["python3", launcher.path, "--host", "127.0.0.1", "--port", "0", "--parent-lease"]
            p.currentDirectoryURL = repo
            var env = ProcessInfo.processInfo.environment
            env["PYTHONUNBUFFERED"] = "1"
            p.environment = env
            let pipe = Pipe()
            p.standardOutput = pipe
            p.standardError = pipe
            // EOF requests graceful shutdown even if the native app is killed.
            let lease = Pipe()
            p.standardInput = lease
            parentLease = lease
            outputPipe = pipe
            process = p
            launched = p
            pipe.fileHandleForReading.readabilityHandler = { [weak self, weak p] handle in
                let data = handle.availableData
                if data.isEmpty { handle.readabilityHandler = nil; return }
                Task { @MainActor [weak self, weak p] in
                    guard let self, let p, self.process === p else { return }
                    self.bootstrap.consume(data)
                }
            }
            // Drain stdout continuously even after bootstrap, without displaying
            // child output that may contain private URLs or provider diagnostics.
            try p.run()
            try? lease.fileHandleForReading.close()

            for _ in 0..<40 {
                guard process === p else { return }
                if !p.isRunning {
                    throw BackendError.launchFailed("The local process exited (status \(p.terminationStatus)). Check the configured Python environment.")
                }
                if let url = bootstrap.ownerURL, await isHealthy(url: url) {
                    guard process === p, p.isRunning else { return }
                    webURL = url
                    state = .running
                    return
                }
                try await Task.sleep(for: .milliseconds(250))
            }
            throw BackendError.timedOut
        } catch {
            guard launched == nil || process === launched else { return }
            let message = error.localizedDescription
            stop()
            lastError = message
            state = .failed(message)
            showError = true
        }
    }

    private func isHealthy(url: URL) async -> Bool {
        guard var parts = URLComponents(url: url, resolvingAgainstBaseURL: false) else { return false }
        parts.path = "/api/health"
        guard let healthURL = parts.url else { return false }
        var request = URLRequest(url: healthURL)
        request.timeoutInterval = 0.8
        do {
            let (data, response) = try await URLSession.shared.data(for: request)
            guard let http = response as? HTTPURLResponse else { return false }
            return NativeBackendProtocol.validHealth(status: http.statusCode, data: data)
        } catch { return false }
    }
}

enum BackendError: LocalizedError {
    case timedOut
    case shutdownTimedOut
    case launchFailed(String)

    var errorDescription: String? {
        switch self {
        case .timedOut: return "ZoeOS did not establish its private local owner session. Check the Python environment and restart the app."
        case .shutdownTimedOut: return "The previous ZoeOS server is still shutting down its video backend. Wait for cleanup to finish, then restart ZoeOS."
        case .launchFailed(let details): return "ZoeOS failed to start. \(details)"
        }
    }
}
