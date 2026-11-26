import SwiftUI
import WebKit

/// Development-only, bundled source rig. The production avatar remains unchanged.
struct ZoeRigDevelopmentPreview: View {
    @ObservedObject var link: ZoeRigLiveLink
    @State private var surfacePanel = "text"
    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            Text("Zoe Rig Lab · v12.93")
                .font(.headline)
                .padding(10)
            Toggle("Mirror live ZoeOS activity (experimental)", isOn: Binding(
                get: { link.enabled }, set: { link.setEnabled($0) }))
                .padding(.horizontal, 10)
                .disabled(link.surfaceBusy)
            Toggle("Protect interface regions and find clear space", isOn: $link.geometryMode)
                .disabled(link.enabled || link.surfaceBusy)
                .padding(.horizontal, 10)
            Text("Geometry mode uses a separate review scene instead of mirroring walking destinations.")
                .font(.caption)
                .padding(.horizontal, 10)
            VStack(alignment: .leading, spacing: 6) {
                Picker("Review surface", selection: $surfacePanel) {
                    Text("Text panel").tag("text")
                    Text("Button panel").tag("button")
                }
                HStack {
                    Button("Climb") { link.surfaceCommand("climb", panel: surfacePanel) }
                    Button("Jump") { link.surfaceCommand("jump", panel: surfacePanel) }
                    Button("Sit") { link.surfaceCommand("sit") }
                    Button("Stand") { link.surfaceCommand("stand") }
                }
                HStack {
                    Button("Dismount") { link.surfaceCommand("dismount") }
                    Button("Settle steps") { link.surfaceCommand("settle") }
                }
                Text(link.enabled ? "Disable live mirror for manual surface controls." : link.surfaceStatus)
                    .font(.caption)
            }
            .disabled(link.enabled || link.surfaceBusy)
            .padding(10)
            if let url = Bundle.main.url(forResource: "Zoe_Rig_v12.93", withExtension: "html") {
                LocalRigWebView(url: url, link: link)
            } else {
                Text("The bundled rig resource is missing.")
                    .padding()
            }
        }
    }
}

private struct LocalRigWebView: NSViewRepresentable {
    let url: URL
    let link: ZoeRigLiveLink

    final class Coordinator: NSObject, WKNavigationDelegate {
        let allowedURL: URL
        let link: ZoeRigLiveLink
        init(url: URL, link: ZoeRigLiveLink) {
            allowedURL = url.standardizedFileURL
            self.link = link
        }
        func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
            link.attachTarget(webView)
        }

        func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction,
                     decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
            guard let target = navigationAction.request.url, target.isFileURL,
                  target.standardizedFileURL == allowedURL else {
                decisionHandler(.cancel)
                return
            }
            decisionHandler(.allow)
        }
    }

    func makeCoordinator() -> Coordinator { Coordinator(url: url, link: link) }

    func makeNSView(context: Context) -> WKWebView {
        let configuration = WKWebViewConfiguration()
        configuration.websiteDataStore = .nonPersistent()
        if let scriptURL = Bundle.main.url(forResource: "zoe-rig-host-link", withExtension: "js"),
           let script = try? String(contentsOf: scriptURL, encoding: .utf8) {
            configuration.userContentController.addUserScript(WKUserScript(source: script,
                injectionTime: .atDocumentEnd, forMainFrameOnly: true))
        }
        let view = WKWebView(frame: .zero, configuration: configuration)
        view.navigationDelegate = context.coordinator
        view.loadFileURL(url, allowingReadAccessTo: url)
        return view
    }

    func updateNSView(_ view: WKWebView, context: Context) {}
    static func dismantleNSView(_ view: WKWebView, coordinator: Coordinator) {
        coordinator.link.detachTarget(view)
    }
}
