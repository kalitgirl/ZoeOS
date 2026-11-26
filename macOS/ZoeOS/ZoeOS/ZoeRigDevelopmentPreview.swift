import SwiftUI
import WebKit

/// Development-only, bundled source rig. The production avatar remains unchanged.
struct ZoeRigDevelopmentPreview: View {
    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            Text("Zoe Rig Lab · v12.93")
                .font(.headline)
                .padding(10)
            if let url = Bundle.main.url(forResource: "Zoe_Rig_v12.93", withExtension: "html") {
                LocalRigWebView(url: url)
            } else {
                Text("The bundled rig resource is missing.")
                    .padding()
            }
        }
    }
}

private struct LocalRigWebView: NSViewRepresentable {
    let url: URL

    final class Coordinator: NSObject, WKNavigationDelegate {
        let allowedURL: URL
        init(url: URL) {
            allowedURL = url.standardizedFileURL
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

    func makeCoordinator() -> Coordinator { Coordinator(url: url) }

    func makeNSView(context: Context) -> WKWebView {
        let configuration = WKWebViewConfiguration()
        configuration.websiteDataStore = .nonPersistent()
        let view = WKWebView(frame: .zero, configuration: configuration)
        view.navigationDelegate = context.coordinator
        view.loadFileURL(url, allowingReadAccessTo: url)
        return view
    }

    func updateNSView(_ view: WKWebView, context: Context) {}
}
