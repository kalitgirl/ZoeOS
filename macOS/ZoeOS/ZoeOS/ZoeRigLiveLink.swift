import Foundation
import AppKit
import SwiftUI
import WebKit

/// Mirrors only bounded animation state between two local views while the owner opts in.
final class ZoeRigLiveLink: ObservableObject {
    @Published private(set) var enabled = false
    @Published var geometryMode = false
    @Published private(set) var overlayMode = false
    @Published private(set) var overlayImage: NSImage?
    @Published private(set) var overlayStatus = "Overlay trial off"
    @Published private(set) var surfaceStatus = "Enable the scene in Rig Lab before using surface controls."
    @Published private(set) var surfaceBusy = false
    private var surfaceGeneration = 0
    private weak var source: WKWebView?
    private weak var target: WKWebView?
    private var sourceOrigin: URL?
    private var timer: Timer?
    private var generation = 0
    private var busy = false
    private var requestStarted: TimeInterval?
    private var lastFrameAt: TimeInterval?
    private var nextRequestAt: TimeInterval = 0
    private var requestInterval: TimeInterval = 0.10
    private var latencyAverage: TimeInterval = 0.08
    private var successfulFrames = 0
    private var reportAt: TimeInterval = 0
    private var reportFrames = 0
    private let maxFrameAge: TimeInterval = 0.75
    private let requestTimeout: TimeInterval = 1.5

    func attachSource(_ view: WKWebView, origin: URL) {
        if source !== view || sourceOrigin != origin {
            source = view
            sourceOrigin = origin
        }
    }

    func setOverlayMode(_ value: Bool) {
        guard value != overlayMode, !surfaceBusy else { return }
        setEnabled(false)
        overlayImage = nil
        overlayMode = value
        overlayStatus = value ? "Preparing transparent overlay…" : "Overlay trial off"
        if value { geometryMode = true }
    }

    func attachTarget(_ view: WKWebView, overlay: Bool = false) {
        guard overlay == overlayMode else { return }
        target = view
        if overlay && !enabled { setEnabled(true); return }
        if enabled {
            view.evaluateJavaScript("window.ZoeRigHostLink?.begin()")
        }
    }

    func surfaceCommand(_ action: String, panel: String = "text") {
        guard !enabled, !surfaceBusy, let target = target else { return }
        guard ["climb", "jump", "sit", "stand", "dismount", "settle"].contains(action),
              ["text", "button"].contains(panel) else { return }
        surfaceBusy = true
        surfaceGeneration += 1
        let ticket = surfaceGeneration
        target.callAsyncJavaScript("return window.ZoeRigSurfaceCommand?.(action,panel) ?? {accepted:false,reason:'Controller unavailable'}",
            arguments: ["action": action, "panel": panel], in: nil, in: .page) { [weak self, weak target] result in
                guard let self = self, self.surfaceGeneration == ticket, self.target === target else { return }
                self.surfaceBusy = false
                switch result {
                case .success(let value):
                    self.surfaceStatus = (value as? [String: Any])?["reason"] as? String ?? "No controller response"
                case .failure:
                    self.surfaceStatus = "Surface request failed"
                }
            }
    }

    func detachTarget(_ view: WKWebView) {
        guard target === view else { return }
        setEnabled(false)
        surfaceGeneration += 1
        surfaceBusy = false
        target = nil
    }

    func setEnabled(_ value: Bool) {
        guard enabled != value, !surfaceBusy else { return }
        generation += 1
        busy = false
        requestStarted = nil
        lastFrameAt = nil
        nextRequestAt = 0
        requestInterval = 0.10
        latencyAverage = 0.08
        successfulFrames = 0
        reportAt = ProcessInfo.processInfo.systemUptime
        reportFrames = 0
        enabled = value
        overlayImage = nil
        if overlayMode { overlayStatus = value ? "Waiting for a valid frame…" : "Overlay stopped; original avatar retained" }
        timer?.invalidate()
        timer = nil
        if value {
            target?.evaluateJavaScript("window.ZoeRigHostLink?.begin()")
            timer = Timer.scheduledTimer(withTimeInterval: 1.0 / 30.0, repeats: true) { [weak self] _ in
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
        guard enabled else { return }
        let now = ProcessInfo.processInfo.systemUptime
        if overlayMode, let last = lastFrameAt, now - last > maxFrameAge {
            overlayImage = nil
            overlayStatus = "Frame stale · original avatar retained"
            lastFrameAt = nil
        }
        if busy {
            if let started = requestStarted, now - started > requestTimeout {
                // Invalidate both callbacks; do not enqueue overlapping WebKit work.
                setEnabled(false)
                if overlayMode { overlayStatus = "Renderer timed out · toggle overlay to retry" }
            }
            return
        }
        guard now >= nextRequestAt, let target = target else { return }
        guard let source = source, trustedSource(source) else {
            overlayImage = nil
            if overlayMode { overlayStatus = "Source unavailable; original avatar retained" }
            target.evaluateJavaScript("window.ZoeRigHostLink?.stop()")
            return
        }
        busy = true
        requestStarted = now
        let ticket = generation
        let useGeometry = geometryMode
        let useOverlay = overlayMode
        let script = """
        (() => {
          const s = window.ZoeMotionRig?.snapshot();
          if (!s || !s.ready) return {ready:false};
          const a = document.getElementById('zoeAvatar');
          const mic = document.getElementById('micBtn');
          const context = a?.classList.contains('speaking') ? 'speaking' :
            mic?.classList.contains('listening') || s.gesture === 'listen' ? 'listening' :
            s.gesture === 'thinking' ? 'thinking' : 'idle';
          const mouth = window.ZoeVoiceOutput?.animationPacket?.();
          const m = s.motion;
          const motion = s.presence?.mode === 'room' && m?.status === 'traveling' && m.target
            ? {status:'traveling', id:m.id, gait:m.gait, target:{x:m.target.x,depth:m.target.depth}} : null;
          const regions = [];
          const viewport = {width:window.visualViewport?.width ?? innerWidth,height:window.visualViewport?.height ?? innerHeight};
          if (\(useGeometry ? "true" : "false")) {
            const v = window.visualViewport;
            const left = v?.offsetLeft ?? 0, top = v?.offsetTop ?? 0;
            const width = v?.width ?? innerWidth, height = v?.height ?? innerHeight;
            if (!(width > 0 && height > 0)) return {ready:false};
            const candidates = [['chat',document.getElementById('chatForm')],['sidebar',document.querySelector('.sidebar')]];
            const extra = [...document.querySelectorAll('[data-zoe-protect]')];
            if (extra.length > 30) return {ready:false};
            extra.forEach((node,i)=>candidates.push(['protected_'+i,node]));
            for (const [id,node] of candidates) {
              if (!node || !node.getClientRects().length) continue;
              const style = getComputedStyle(node);
              if (style.visibility === 'hidden' || style.display === 'none') continue;
              const b = node.getBoundingClientRect();
              const x0 = Math.max(0,Math.min(1,(b.left-left)/width)), y0 = Math.max(0,Math.min(1,(b.top-top)/height));
              const x1 = Math.max(0,Math.min(1,(b.right-left)/width)), y1 = Math.max(0,Math.min(1,(b.bottom-top)/height));
              if (x1>x0 && y1>y0) regions.push({id,x:x0,y:y0,w:x1-x0,h:y1-y0});
            }
          }
          return {ready:true, faceViewer:s.faceViewer === true, motion, geometryMode:\(useGeometry ? "true" : "false"), regions, viewport, overlayMode:\(useOverlay ? "true" : "false"),
            viseme:typeof mouth?.viseme === 'string' ? mouth.viseme : null,
            visemeSource:mouth?.source === 'timed-cues' ? 'timed-cues' : null,
            voiceTiming:mouth?.timing ?? null,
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
                self.requestStarted = nil
                self.lastFrameAt = nil
                self.nextRequestAt = ProcessInfo.processInfo.systemUptime + 0.2
                self.overlayImage = nil
                if useOverlay { self.overlayStatus = "Source invalid; original avatar retained" }
                self.target?.evaluateJavaScript("window.ZoeRigHostLink?.stop()")
                return
            }
            let script = useOverlay
                ? "return window.ZoeRigHostLink?.apply(packet) === true ? window.ZoeRigOverlayFrame?.() ?? null : null"
                : "return window.ZoeRigHostLink?.apply(packet) ?? false"
            target.callAsyncJavaScript(script, arguments: ["packet": packet], in: nil, in: .page) { [weak self, weak target] result in
                guard let self = self, self.generation == ticket, self.target === target else { return }
                let now = ProcessInfo.processInfo.systemUptime
                let elapsed = max(0, now - (self.requestStarted ?? now))
                self.requestStarted = nil
                self.busy = false
                guard useOverlay else {
                    // Faster cue polling during speaking; idle retains 10 Hz.
                    let interval: TimeInterval = (packet["context"] as? String == "speaking") ? 1.0 / 30.0 : 0.10
                    self.nextRequestAt = now + max(0, interval - elapsed)
                    return
                }
                // Backpressure: 5–30 requests/s, reserving headroom for drawing and decoding.
                self.latencyAverage = 0.8 * self.latencyAverage + 0.2 * elapsed
                self.requestInterval = min(0.20, max(1.0 / 30.0, self.latencyAverage * 1.25))
                self.nextRequestAt = now + max(0, self.requestInterval - elapsed)
                if case .success(let raw) = result, let frame = raw as? [String: Any],
                   frame["status"] as? String == "unchanged" {
                    // A duplicate engine clock is not a newly rendered frame.
                    return
                }
                if case .success(let raw) = result, let frame = raw as? [String: Any],
                   frame["status"] as? String == "frame", let encoded = frame["png"] as? String,
                   encoded.utf8.count <= 2_000_000, let bytes = Data(base64Encoded: encoded),
                   let bitmap = NSBitmapImageRep(data: bytes), bitmap.pixelsWide == 700,
                   bitmap.pixelsHigh == 600, bitmap.hasAlpha {
                    let image = NSImage(size: NSSize(width: 700, height: 600))
                    image.addRepresentation(bitmap)
                    self.overlayImage = image
                    self.lastFrameAt = ProcessInfo.processInfo.systemUptime
                    self.successfulFrames += 1
                    self.reportFrames += 1
                    let window = now - self.reportAt
                    if window >= 1.0 {
                        let fps = Double(self.reportFrames) / window
                        self.overlayStatus = String(format: "Overlay trial · %.1f delivered FPS · original retained", fps)
                        self.reportAt = now
                        self.reportFrames = 0
                    } else if self.successfulFrames == 1 {
                        self.overlayStatus = "Overlay trial active · measuring delivered FPS"
                    }
                } else {
                    self.overlayImage = nil
                    self.lastFrameAt = nil
                    self.overlayStatus = "No valid overlay frame · original avatar retained"
                }
            }
        }
    }

    deinit { timer?.invalidate() }
}
