import Foundation
import SwiftUI
import WebKit

/// Mirrors only bounded animation state between two local views while the owner opts in.
final class ZoeRigLiveLink: ObservableObject {
    @Published private(set) var enabled = false
    private weak var source: WKWebView?
    private weak var target: WKWebView?
    private var sourceOrigin: URL?
    private var timer: Timer?
    private var generation = 0
    private var busy = false

    func attachSource(_ view: WKWebView, origin: URL) {
        if source !== view || sourceOrigin != origin {
            source = view
            sourceOrigin = origin
        }
    }

    func attachTarget(_ view: WKWebView) {
        target = view
        if enabled {
            view.evaluateJavaScript("window.ZoeRigHostLink?.begin()")
        }
    }

    func detachTarget(_ view: WKWebView) {
        guard target === view else { return }
        setEnabled(false)
        target = nil
    }

    func setEnabled(_ value: Bool) {
        guard enabled != value else { return }
        generation += 1
        busy = false
        enabled = value
        timer?.invalidate()
        timer = nil
        if value {
            target?.evaluateJavaScript("window.ZoeRigHostLink?.begin()")
            timer = Timer.scheduledTimer(withTimeInterval: 0.10, repeats: true) { [weak self] _ in
                self?.sample()
            }
        } else {
            target?.evaluateJavaScript("window.ZoeRigHostLink?.stop()")
        }
    }

    private func trustedSource(_ view: WKWebView) -> Bool {
        guard let origin = sourceOrigin, let current = view.url else { return false }
        return origin.scheme == "http" && origin.host == "127.0.0.1" &&
            current.scheme == origin.scheme && current.host == origin.host && current.port == origin.port
    }

    private func sample() {
        guard enabled, !busy, let target = target else { return }
        guard let source = source, trustedSource(source) else {
            target.evaluateJavaScript("window.ZoeRigHostLink?.stop()")
            return
        }
        busy = true
        let ticket = generation
        let script = """
        (() => {
          const s = window.ZoeMotionRig?.snapshot();
          if (!s || !s.ready) return {ready:false};
          const a = document.getElementById('zoeAvatar');
          const mic = document.getElementById('micBtn');
          const context = a?.classList.contains('speaking') ? 'speaking' :
            mic?.classList.contains('listening') || s.gesture === 'listen' ? 'listening' :
            s.gesture === 'thinking' ? 'thinking' : 'idle';
          const mouth = window.ZoeVoiceOutput?.animationSnapshot?.();
          const m = s.motion;
          const motion = s.presence?.mode === 'room' && m?.status === 'traveling' && m.target
            ? {status:'traveling', id:m.id, gait:m.gait, target:{x:m.target.x,depth:m.target.depth}} : null;
          return {ready:true, faceViewer:s.faceViewer === true, motion,
            viseme:typeof mouth?.viseme === 'string' ? mouth.viseme : null,
            visemeSource:mouth?.source === 'timed-cues' ? 'timed-cues' : null,
            paused:!!(s.paused || s.suspended || document.hidden),
            reducedMotion:matchMedia('(prefers-reduced-motion: reduce)').matches,
            context, mood:String(s.mood || '').slice(0,32), gesture:String(s.gesture || '').slice(0,32)};
        })()
        """
        source.evaluateJavaScript(script) { [weak self, weak source, weak target] result, error in
            guard let self = self, self.generation == ticket, self.enabled else { return }
            guard let source = source, let target = target, self.source === source,
                  self.target === target, self.trustedSource(source), error == nil,
                  let packet = result as? [String: Any] else {
                self.busy = false
                self.target?.evaluateJavaScript("window.ZoeRigHostLink?.stop()")
                return
            }
            target.callAsyncJavaScript("return window.ZoeRigHostLink?.apply(packet) ?? false",
                arguments: ["packet": packet], in: nil, in: .page) { [weak self] _ in
                    guard let self = self, self.generation == ticket else { return }
                    self.busy = false
                }
        }
    }

    deinit { timer?.invalidate() }
}
