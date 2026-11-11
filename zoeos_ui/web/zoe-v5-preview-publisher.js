/* Respond only to a review tab's explicit requests; never modify the active avatar. */
(() => {
  'use strict';
  if (!window.ZoeV5MotionBridge) return;
  const bridge = window.ZoeV5MotionBridge.startPublisher({
    getSnapshot() { return window.ZoeMotionRig?.snapshot?.() || null; },
  });
  window.addEventListener('pagehide', () => bridge.close(), {once: true});
})();
