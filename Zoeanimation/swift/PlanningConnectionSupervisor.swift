import Foundation

/// Reconnects on demand before the next command. Never retries a command
/// whose outcome is unknown. Requires one supervisor per database.
actor PlanningConnectionSupervisor {
    private let python: URL
    private let repository: URL
    private let database: URL
    private var client: PlanningBridgeClient?
    private var busy = false

    enum SupervisorError: Error {
        case busy, recoveryRejected
    }

    init(python: URL, repository: URL, database: URL) {
        self.python = python
        self.repository = repository
        self.database = database
    }

    private func connect() async throws -> PlanningBridgeClient {
        if let current = client {
            if await current.isHealthy() { return current }
            await current.stop()
            client = nil
        }
        let next = try PlanningBridgeClient(python: python,
                                            repository: repository,
                                            database: database)
        do {
            let response = try await next.send(.init(command: "recover"))
            guard response.ok else { throw SupervisorError.recoveryRejected }
            client = next
            return next
        } catch {
            await next.stop()
            throw error
        }
    }

    func send(_ command: PlanningBridgeClient.Command) async throws -> PlanningBridgeClient.Response {
        guard !busy else { throw SupervisorError.busy }
        busy = true
        defer { busy = false }
        let current = try await connect()
        do {
            return try await current.send(command)
        } catch {
            await current.stop()
            client = nil
            throw error
        }
    }

    func recover() async throws -> PlanningBridgeClient.Response {
        try await send(.init(command: "recover"))
    }

    func disconnect() async throws {
        guard !busy else { throw SupervisorError.busy }
        busy = true
        defer { busy = false }
        if let current = client { await current.stop() }
        client = nil
    }
}
