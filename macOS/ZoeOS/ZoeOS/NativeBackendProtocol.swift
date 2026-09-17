import Foundation

// The child process's private stdout is a local bootstrap channel, not a log.
// Retain only a bounded partial line and the validated, in-memory launch URL.
struct NativeBackendProtocol {
    private var line = Data()
    private var oversized = false
    private(set) var ownerURL: URL?

    mutating func consume(_ data: Data) {
        guard ownerURL == nil else { return }
        for byte in data {
            if byte == 10 {
                if !oversized, let value = Self.parse(String(decoding: line, as: UTF8.self)) {
                    ownerURL = value
                    line.removeAll()
                    return
                }
                line.removeAll(keepingCapacity: true)
                oversized = false
            } else if !oversized {
                if line.count < 4096 { line.append(byte) }
                else { line.removeAll(keepingCapacity: true); oversized = true }
            }
        }
    }

    static func parse(_ line: String) -> URL? {
        let prefix = "ZoeCode owner session: "
        guard line.hasPrefix(prefix) else { return nil }
        let raw = String(line.dropFirst(prefix.count)).trimmingCharacters(in: .newlines)
        guard let parts = URLComponents(string: raw), parts.scheme == "http",
              parts.host == "127.0.0.1", let port = parts.port, (1...65535).contains(port),
              parts.user == nil, parts.password == nil, parts.query == nil, parts.fragment == nil,
              parts.percentEncodedPath.range(of: "^/session/[A-Za-z0-9_-]{43}$", options: .regularExpression) != nil,
              let url = parts.url, url.absoluteString == raw else { return nil }
        return url
    }

    static func validHealth(status: Int, data: Data) -> Bool {
        guard status == 200, let body = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { return false }
        return body["service"] as? String == "zoeos-ui" && body["ok"] as? Bool == true
    }
}

struct ZoePageLoadState {
    private var requested: URL?
    mutating func shouldLoad(_ url: URL) -> Bool {
        guard requested != url else { return false }
        requested = url
        return true
    }
}
