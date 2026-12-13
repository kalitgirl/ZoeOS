import SwiftUI
import WebKit

struct ZoeWebView: NSViewRepresentable {
    let url: URL
    let rigLink: ZoeRigLiveLink

    final class Coordinator {
        var navigation = ZoePageLoadState()
    }

    func makeCoordinator() -> Coordinator { Coordinator() }

    func makeNSView(context: Context) -> WKWebView {
        let configuration = WKWebViewConfiguration()
        configuration.websiteDataStore = .nonPersistent()
        let view = WKWebView(frame: .zero, configuration: configuration)
        rigLink.attachSource(view, origin: url)
        if context.coordinator.navigation.shouldLoad(url) { view.load(URLRequest(url: url)) }
        return view
    }

    func updateNSView(_ webView: WKWebView, context: Context) {
        // The owner URL redirects to /. Do not reload it on every SwiftUI update.
        rigLink.attachSource(webView, origin: url)
        guard context.coordinator.navigation.shouldLoad(url) else { return }
        webView.load(URLRequest(url: url))
    }
}
