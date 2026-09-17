import Foundation

@main struct NativeBootstrapTests {
    static func main() {
        let token = String(repeating: "x", count: 43) // Synthetic test data only.
        let raw = "http://127.0.0.1:12345/session/\(token)"
        let line = "ZoeCode owner session: \(raw)\n"
        var parser = NativeBackendProtocol()
        for byte in Data(line.utf8) { parser.consume(Data([byte])) }
        precondition(parser.ownerURL?.absoluteString == raw, "chunked bootstrap")
        for bad in [raw.replacingOccurrences(of: "127.0.0.1", with: "example.com"),
                    raw.replacingOccurrences(of: "http:", with: "https:"),
                    raw.replacingOccurrences(of: ":12345", with: ":0"),
                    raw + "?redirect=outside", raw + "#fragment", raw + "/extra",
                    raw.replacingOccurrences(of: "/session/", with: "/session/%78"),
                    raw.replacingOccurrences(of: "127.0.0.1", with: "user@127.0.0.1")] {
            precondition(NativeBackendProtocol.parse("ZoeCode owner session: " + bad) == nil)
        }
        var long = NativeBackendProtocol()
        long.consume(Data((String(repeating: "z", count: 20000) + line).utf8))
        precondition(long.ownerURL == nil, "oversized line discarded")
        long.consume(Data(line.utf8))
        precondition(long.ownerURL?.absoluteString == raw, "resumes at line boundary")
        let healthy = Data(#"{"ok":true,"service":"zoeos-ui"}"#.utf8)
        precondition(NativeBackendProtocol.validHealth(status: 200, data: healthy))
        precondition(!NativeBackendProtocol.validHealth(status: 404, data: healthy))
        precondition(!NativeBackendProtocol.validHealth(status: 200, data: Data(#"{"ok":true}"#.utf8)))
        precondition(!NativeBackendProtocol.validHealth(status: 200, data: Data("not json".utf8)))
        var navigation = ZoePageLoadState()
        let url = URL(string: raw)!
        precondition(navigation.shouldLoad(url))
        precondition(!navigation.shouldLoad(url), "redirect to / must not restart bootstrap")
        precondition(navigation.shouldLoad(URL(string: raw.replacingOccurrences(of: "12345", with: "12346"))!))
        print("Native bootstrap: 18 checks passed (synthetic session; no credentials logged).")
    }
}
