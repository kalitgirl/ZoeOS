import SwiftUI
import WebKit

/// Development-only, bundled source rig. The production avatar remains unchanged.
struct ZoeRigDevelopmentPreview: View {
    @ObservedObject var link: ZoeRigLiveLink
    @State private var surfacePanel = "text"
    @State private var rigReview = "baseline"
    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            Text("Zoe Rig Lab · v12.93")
                .font(.headline)
                .padding(10)
            Picker("Rig revision", selection: $rigReview) {
                Text("v12.93 live baseline").tag("baseline")
                Text("v13.42 consolidated").tag("Zoe_Rig_v13.42_Consolidated")
                Text("v13.4 upper-body performance").tag("Zoe_Rig_v13.4_UpperBody")
                Text("ZoeStyles snapshot").tag("ZoeStyles_Review")
                Text("Combined surface candidate").tag("Zoe_Rig_Combined_Surface_Candidate")
            }
            .pickerStyle(.menu)
            .disabled(link.enabled || link.surfaceBusy)
            .padding(.horizontal, 10)
            if rigReview != "baseline" {
                Text("Standalone candidate review only. Native activity, overlay and surface controls are disconnected.")
                    .font(.caption)
                    .padding(10)
                if let url = Bundle.main.url(forResource: rigReview, withExtension: "html", subdirectory: "ZoeRig/Candidates") {
                    LocalRigWebView(url: url, link: link, reviewOnly: true)
                        .id(rigReview)
                } else {
                    Text("Candidate resource missing.").padding()
                }
            } else {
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
            if let url = Bundle.main.url(forResource: "Zoe_Rig_v12.93", withExtension: "html", subdirectory: "ZoeRig") {
                LocalRigWebView(url: url, link: link)
                    .id("baseline-12.93")
            } else {
                Text("The bundled rig resource is missing.")
                    .padding()
            }
            }
        }
    }
}

private struct LocalRigWebView: NSViewRepresentable {
    let url: URL
    let link: ZoeRigLiveLink
    var overlay = false
    var reviewOnly = false

    final class Coordinator: NSObject, WKNavigationDelegate {
        let allowedURL: URL
        let link: ZoeRigLiveLink
        let overlay: Bool
        let reviewOnly: Bool
        init(url: URL, link: ZoeRigLiveLink, overlay: Bool, reviewOnly: Bool) {
            allowedURL = url.standardizedFileURL
            self.link = link
            self.overlay = overlay
            self.reviewOnly = reviewOnly
        }
        func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
            guard !reviewOnly else { return }
            link.attachTarget(webView, overlay: overlay)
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

    func makeCoordinator() -> Coordinator { Coordinator(url: url, link: link, overlay: overlay, reviewOnly: reviewOnly) }

    func makeNSView(context: Context) -> WKWebView {
        let configuration = WKWebViewConfiguration()
        configuration.websiteDataStore = .nonPersistent()
        if !reviewOnly, let scriptURL = Bundle.main.url(forResource: "zoe-rig-host-link", withExtension: "js", subdirectory: "ZoeRig"),
           let script = try? String(contentsOf: scriptURL, encoding: .utf8) {
            configuration.userContentController.addUserScript(WKUserScript(source: script,
                injectionTime: .atDocumentEnd, forMainFrameOnly: true))
        }
        if reviewOnly, let stateURL = Bundle.main.url(forResource: "zoe-rig-character-state", withExtension: "js", subdirectory: "ZoeRig"),
           let script = try? String(contentsOf: stateURL, encoding: .utf8) {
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
        if !coordinator.reviewOnly { coordinator.link.detachTarget(view) }
    }
}

/// Offscreen-in-window rig evaluation; only alpha PNG frames reach the visible native layer.
struct ZoeRigOverlayRenderer: View {
    @ObservedObject var link: ZoeRigLiveLink
    var body: some View {
        GeometryReader { geometry in
            ZStack {
                if let url = Bundle.main.url(forResource: "Zoe_Rig_v12.93", withExtension: "html", subdirectory: "ZoeRig") {
                    LocalRigWebView(url: url, link: link, overlay: true)
                        .frame(width: 700, height: 600)
                        .opacity(0)
                        .accessibilityHidden(true)
                }
                if let image = link.overlayImage {
                    Image(nsImage: image)
                        .resizable()
                        .aspectRatio(7.0 / 6.0, contentMode: .fit)
                        .frame(width: geometry.size.width, height: geometry.size.height)
                }
            }
            .frame(width: geometry.size.width, height: geometry.size.height)
            .clipped()
        }
        .allowsHitTesting(false)
        .accessibilityHidden(true)
    }
}
