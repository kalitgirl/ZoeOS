/* ZoeOS integrated full-body painted rig v0.4.2.
 * One canvas, one simulation clock, one RAF. Interaction sources hold attention
 * independently. Replaced/interrupted journeys always settle their promises.
 */
(() => {
  'use strict';
  const stage = document.getElementById('zoeStage');
  const avatar = document.getElementById('zoeAvatar');
  const canvas = document.getElementById('zoeWorldCanvas');
  const atlas = document.getElementById('zoeTurnaroundAtlas');
  const host = document.getElementById('zoePresence');
  const bubble = document.getElementById('speechBubble');
  const home = document.getElementById('homeView');
  if (!stage || !avatar || !canvas || !atlas || !host || !window.ZoePresenceLayout || !window.ZoeRoomMotion || !window.ZoeGaitPose || !window.ZoeCharacter) return;

  window.ZoeIntegratedRigActive = true;
  const anchors = {
    center: {x: .50, depth: .10}, left: {x: .24, depth: .30},
    right: {x: .76, depth: .30}, bottom: {x: .50, depth: .07},
    edge_perch: {x: .76, depth: .55}, sidebar_lean: {x: .18, depth: .42},
    safe_corner: {x: .82, depth: .68},
  };
  const moodSignals = {
    calm: {energy: .55, stress: .12}, curious: {energy: .72, stress: .10},
    playful: {energy: .82, stress: .08}, excited: {energy: .92, stress: .20},
    concerned: {energy: .45, stress: .68}, tired: {energy: .25, stress: .24},
  };
  const ambientAnchors = ['left', 'safe_corner', 'right', 'edge_perch', 'center'];
  const styleCycle = ['walk', 'stroll', 'brisk', 'walk', 'tiptoe', 'walk', 'skip'];
  const reducedMedia = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : {matches: false};
  const attention = new Set();
  let phase = 'loading', renderer, motion, gait, motionState, poseState;
  let frameHandle = null, lastFrame = null, clock = 0, loadTimer = null;
  let observer, layoutObserver, resizeObserver, metrics, paused = false, suspended = false;
  let presence, layoutInput, displayMotion, dockSide = 'right', surfaceSize = '';
  const originalParents = [canvas, avatar, bubble].filter(Boolean).map(node => ({node, parent: node.parentNode, next: node.nextSibling}));
  let nextId = 1, pending = null, styleIndex = 0;
  let activity = 'none', mood = 'calm', gesture = 'idle', gestureUntil = 0;
  let lastClassGesture = '', idleSeconds = 0, nextWander = 14;
  let gestureOffset = {armSwing: 0, headTilt: 0, bob: 0};
  let characterHints = null;
  let lookTarget = null;
  let interfaceAttention = null;
  function lookAtElement(element, duration=1800) {
    if (!alive() || !element?.getBoundingClientRect) return false;
    const box=element.getBoundingClientRect(), bounds=stage.getBoundingClientRect();
    const point=window.ZoeGazePolicy?.pointerTarget(box.left+box.width/2,box.top+box.height/2,bounds);
    if(!point)return false;
    interfaceAttention={point,until:clock+Math.max(0,Math.min(5,Number.isFinite(duration)?duration/1000:1.8))};
    return true;
  }
  let gazeState = {headYaw: 0, headPitch: 0, eyeX: 0, eyeY: 0};
  function setLookTarget(x, y) {
    if (!Number.isFinite(x) || !Number.isFinite(y)) return false;
    lookTarget = {x: Math.max(-1, Math.min(1, x)), y: Math.max(-1, Math.min(1, y))};
    return true;
  }
  // Local-only gaze target: pointer coordinates never enter network requests,
  // Chronicles or persisted character DNA.
  function onPointerGaze(event) {
    if (phase !== 'ready' || paused || suspended || document.hidden || reducedMedia.matches) return;
    const policy = window.ZoeGazePolicy;
    const point = policy?.pointerTarget?.(event.clientX, event.clientY,
      stage.getBoundingClientRect());
    if (!point) { resetPointerGaze(); return; }
    setLookTarget(point.x, point.y);
  }
  function resetPointerGaze() { lookTarget = null; }
  const affect = () => moodSignals[mood] || moodSignals.calm;
  function setCharacterHints(value) {
    const policy = window.ZoeCharacterMotionPolicy;
    characterHints = policy && policy.normalize(value) ? value : null;
    return !!characterHints;
  }
  const alive = () => phase === 'loading' || phase === 'ready';
  const attending = () => attention.size > 0;
  const active = () => phase === 'ready' && !paused && !suspended && !document.hidden;
  const isMoving = () => active() && !reducedMedia.matches && presence && presence.mode === 'room'
    && !!motionState && (motionState.status === 'traveling' || motionState.status === 'stopping');

  function publishLocomotion() {
    const moving = !!isMoving();
    avatar.classList.toggle('walking', moving);
    avatar.dataset.locomotion = moving ? 'moving' : 'idle';
  }

  function settlePending(arrived) {
    const command = pending;
    pending = null;
    if (command) command.resolve(arrived);
  }
  function cancelFrame() {
    if (frameHandle != null) cancelAnimationFrame(frameHandle);
    frameHandle = null;
    lastFrame = null;
  }
  function scheduleFrame() {
    if (active() && !reducedMedia.matches && frameHandle == null) frameHandle = requestAnimationFrame(frame);
  }
  function updateAvatarHitTarget() {
    if (!motionState || !metrics) return;
    const p = window.ZoeCharacter.project(motionState.position);
    const height = metrics.bodyHeight * metrics.fit;
    avatar.style.setProperty('--x', `${metrics.ox + p.x * metrics.fit}px`);
    avatar.style.setProperty('--y', `${metrics.oy + p.y * metrics.fit}px`);
    avatar.style.setProperty('--zoe-hit-height', `${height}px`);
    avatar.style.setProperty('--zoe-hit-width', `${Math.max(32, height * .49)}px`);
    const safe = presence.safe;
    const x = metrics.ox + p.x * metrics.fit, y = metrics.oy + p.y * metrics.fit;
    const bubbleWidth = Math.min(250, safe.width), bubbleHeight = Math.min(150, safe.height * .38);
    const clamp = (value, low, high) => Math.max(low, Math.min(high, value));
    host.style.setProperty('--zoe-bubble-x', `${clamp(x - bubbleWidth - height * .30, safe.left, safe.right - bubbleWidth)}px`);
    host.style.setProperty('--zoe-bubble-y', `${clamp(y - height - bubbleHeight - 12, safe.top, safe.bottom - bubbleHeight)}px`);
    host.style.setProperty('--zoe-bubble-width', `${bubbleWidth}px`);
    host.style.setProperty('--zoe-bubble-height', `${bubbleHeight}px`);
  }
  function place() {
    if (!layoutInput || !motionState) return;
    presence = window.ZoePresenceLayout.compute({...layoutInput, position: motionState.position,
      previousMode: presence && presence.mode, side: dockSide});
    metrics = presence.layout;
    host.dataset.mode = presence.mode;
  }
  function presentation(dt) {
    if (!presence || presence.mode === 'room') { displayMotion = motionState; return motionState; }
    // Keep the journey at its room coordinate while docked; feet settle instead
    // of walking on the spot. The same gait and renderer remain alive.
    const previousYaw = displayMotion ? displayMotion.yaw : motionState.yaw;
    const yaw = reducedMedia.matches ? 0 : previousYaw + Math.atan2(Math.sin(-previousYaw), Math.cos(-previousYaw)) * (1 - Math.exp(-dt / .18));
    displayMotion = {...motionState, yaw, speed: 0, velocity: {x: 0, depth: 0}, status: 'idle', events: []};
    return displayMotion;
  }
  function draw(dt = 0) {
    const gazePolicy = window.ZoeGazePolicy;
    if (gazePolicy) {
      const position = motionState?.position;
      const destination = pending?.destination;
      const direction = position && destination ? {x:(destination.x-position.x)*3,y:(destination.depth-position.depth)*2} : null;
      if(interfaceAttention&&clock>=interfaceAttention.until)interfaceAttention=null;
      const selected = window.ZoeAttentionPolicy?.select({destination:direction,pointer:lookTarget,interfaceTarget:interfaceAttention?.point,moving:!!isMoving(),attending:attending()||!!interfaceAttention,hints:characterHints,seed:(clock%12)/12,reducedMotion:reducedMedia.matches}) || lookTarget || {x:0,y:0};
      const aim = gazePolicy.target(selected.x, selected.y, {
        attending: attending(), reducedMotion: reducedMedia.matches,
      });
      gazeState = reducedMedia.matches ? aim : gazePolicy.smooth(gazeState, aim, dt);
    }
    place();
    publishLocomotion();
    const target = {armSwing: 0, headTilt: 0, bob: 0};
    if (clock >= gestureUntil) gesture = 'idle';
    const pulse = Math.sin(clock * 9);
    if (!reducedMedia.matches) {
      if (gesture === 'wave') target.armSwing = -.72 + pulse * .20;
      else if (gesture === 'point') target.armSwing = -.48;
      else if (gesture === 'celebrate') target.armSwing = -.82;
      else if (gesture === 'thinking') { target.headTilt = .07; target.armSwing = -.14; }
      else if (gesture === 'flirty' || gesture === 'shy') target.headTilt = -.08;
      else if (gesture === 'nod' || gesture === 'laugh') target.bob = Math.abs(pulse) * .006;
      else if (gesture === 'stretch') target.armSwing = -.58;
      const alpha = 1 - Math.exp(-dt / .13);
      for (const key of Object.keys(target)) gestureOffset[key] += (target[key] - gestureOffset[key]) * alpha;
    } else gestureOffset = target;
    const pose = {...poseState};
    for (const key of Object.keys(target)) pose[key] = (pose[key] || 0) + gestureOffset[key];
    // The retained painted runtime is now recovery-only. ZoeOS continues
    // simulation, voice and hit testing while v5.10 owns the visible artwork.
    if (!window.ZoeV510PrimaryReady) {
      renderer.draw(displayMotion || motionState, pose, {activity, time: clock, reducedMotion: reducedMedia.matches, layout: metrics});
    }
    updateAvatarHitTarget();
  }
  function resize() {
    if (phase !== 'ready' && phase !== 'failed') return;
    try {
      const viewport = window.visualViewport;
      const width = Math.max(1, window.innerWidth), height = Math.max(1, window.innerHeight);
      // Pin CSS and backing-store coordinates to the same layout viewport,
      // including browsers whose scrollbars reduce the visible viewport width.
      host.style.setProperty('width', `${width}px`);
      host.style.setProperty('height', `${height}px`);
      layoutInput = {stage: stage.getBoundingClientRect(),
        viewport: {left: viewport ? viewport.offsetLeft : 0, top: viewport ? viewport.offsetTop : 0,
          width: viewport ? viewport.width : width, height: viewport ? viewport.height : height},
        obstacles: [document.getElementById('chatForm'), document.querySelector('.sidebar')].filter(Boolean).map(node => node.getBoundingClientRect()),
        secondary: (!!home && home.classList.contains('secondary-mode'))
          || (!!document.body.dataset.zoeView && document.body.dataset.zoeView !== 'home')};
      if (phase === 'failed') { placeFallback(); return; }
      const size = `${width}:${height}:${window.devicePixelRatio || 1}`;
      if (size !== surfaceSize) { renderer.resize(width, height, window.devicePixelRatio || 1); surfaceSize = size; }
      draw();
    } catch (error) { fail(error); }
  }
  function placeFallback() {
    // Failure ends painted simulation, not ownership of on-screen placement.
    // Use independent coordinates: legacy app gestures may still write --x/--y.
    presence = window.ZoePresenceLayout.compute({...layoutInput, position: anchors.center,
      secondary: true, previousMode: 'compact', side: dockSide});
    host.dataset.mode = 'compact';
    const {frame, safe} = presence;
    const height = Math.min(frame.height, frame.width * 230 / 125);
    const width = height * 125 / 230;
    const x = frame.left + frame.width / 2, y = frame.bottom;
    for (const [key, value] of Object.entries({x, y, width, height}))
      avatar.style.setProperty(`--zoe-fallback-${key}`, `${value}px`);
    const bubbleWidth = Math.min(250, safe.width), bubbleHeight = Math.min(150, safe.height * .38);
    const clamp = (value, low, high) => Math.max(low, Math.min(high, value));
    host.style.setProperty('--zoe-bubble-x', `${clamp(x - bubbleWidth - width / 2, safe.left, safe.right - bubbleWidth)}px`);
    host.style.setProperty('--zoe-bubble-y', `${clamp(y - height - bubbleHeight - 12, safe.top, safe.bottom - bubbleHeight)}px`);
    host.style.setProperty('--zoe-bubble-width', `${bubbleWidth}px`);
    host.style.setProperty('--zoe-bubble-height', `${bubbleHeight}px`);
  }
  function startFallbackPresence() {
    host.appendChild(avatar);
    if (bubble) host.appendChild(bubble);
    canvas.hidden = true;
    avatar.classList.add('fallback-presence');
    host.hidden = false;
    syncFallbackMotion();
    resize();
    window.addEventListener('resize', resize);
    document.addEventListener('scroll', resize, {capture: true, passive: true});
    if (window.visualViewport) {
      window.visualViewport.addEventListener('resize', resize);
      window.visualViewport.addEventListener('scroll', resize);
    }
    resizeObserver = typeof ResizeObserver === 'function' ? new ResizeObserver(resize) : null;
    if (resizeObserver) {
      const chat = document.getElementById('chatForm');
      if (chat) resizeObserver.observe(chat);
    }
    window.addEventListener('pagehide', onPageHide);
    window.addEventListener('pageshow', onPageShow);
    document.addEventListener('visibilitychange', syncLoop);
  }
  function syncFallbackMotion() {
    avatar.classList.toggle('motion-paused', paused || suspended || document.hidden);
    window.ZoeMeshRig?.setPaused?.(paused);
    window.ZoeMeshRig?.setSuspended?.(suspended);
  }
  function chooseGait(destination, requested) {
    if (requested && Object.hasOwn(window.ZoeRoomMotion.SPEEDS, requested)) return requested;
    const here = motionState ? motionState.position : anchors.center;
    const distance = Math.hypot(destination.x - here.x, destination.depth - here.depth);
    if (distance > .56 && affect().energy > .78) return 'run';
    const choice = styleCycle[styleIndex++ % styleCycle.length];
    if (choice === 'skip' && affect().energy < .65) return 'walk';
    if (choice === 'brisk' && affect().energy < .42) return 'stroll';
    const policy = window.ZoeCharacterMotionPolicy;
    return policy ? policy.selectGait(characterHints, choice, {
      energy: affect().energy, attending: attending(), paused: paused || suspended,
      compact: !!(presence && presence.mode === 'compact'),
      reducedMotion: reducedMedia.matches,
    }) : choice;
  }
  function dispatchPending() {
    if (!pending || pending.started || phase !== 'ready' || attending() || paused || suspended || document.hidden || (presence && presence.mode === 'compact')) return;
    const accepted = motion.moveTo({id: pending.id, destination: pending.destination});
    motionState = motion.snapshot();
    if (!accepted) { settlePending(false); return; }
    pending.started = true;
    idleSeconds = 0;
    avatar.dataset.gait = pending.destination.gait;
    publishLocomotion();
    scheduleFrame();
  }
  function moveToPoint(destination, options = {}) {
    // Reject invalid input without replacing a valid journey.
    if (!alive() || reducedMedia.matches || !destination || !Number.isFinite(destination.x) || !Number.isFinite(destination.depth)) return Promise.resolve(false);
    options = options || {};
    const point = {x: Math.max(.13, Math.min(.87, destination.x)), depth: Math.max(.07, Math.min(.84, destination.depth))};
    const selected = chooseGait(point, options.gait);
    const baselinePace = .88 + affect().energy * .28;
    const pace = Number.isFinite(options.pace)
      ? Math.max(.65, Math.min(1.35, options.pace))
      : (window.ZoeCharacterMotionPolicy
        ? window.ZoeCharacterMotionPolicy.selectPace(characterHints, baselinePace)
        : baselinePace);
    settlePending(false);
    // During loading or attention, retain only the latest explicit destination.
    return new Promise(resolve => {
      pending = {id: nextId++, destination: {...point, gait: selected, pace}, resolve, started: false};
      dispatchPending();
    });
  }
  function moveTo(name, options) { return moveToPoint(Object.hasOwn(anchors, name) ? anchors[name] : anchors.center, options); }
  function stopWalking() {
    settlePending(false);
    if (motion) motionState = motion.stop({immediate: reducedMedia.matches || !alive()});
    idleSeconds = 0;
    publishLocomotion();
  }
  function setFaceViewer(value, source = 'host') {
    if (!alive()) return;
    const wasAttending = attending();
    if (value === true) attention.add(source); else attention.delete(source);
    if (!wasAttending && attending()) stopWalking();
    if (wasAttending && !attending()) dispatchPending();
    if (phase === 'ready' && reducedMedia.matches) parkReduced();
  }
  function setGesture(value, duration = 1800) {
    if (!alive()) return;
    gesture = !reducedMedia.matches && typeof value === 'string' ? value : 'idle';
    gestureUntil = clock + (Number.isFinite(duration) ? Math.max(0, duration) : 1800) / 1000;
    const className = [...avatar.classList].find(item => item.startsWith('g-') && item !== 'g-phone') || '';
    if (gesture === (className ? className.slice(2) : 'idle')) lastClassGesture = className;
  }
  function readSemanticState() {
    setFaceViewer(avatar.classList.contains('speaking') || avatar.classList.contains('g-listen'), 'dom');
    activity = avatar.classList.contains('g-phone') ? 'phone' : 'none';
    const name = [...avatar.classList].find(item => item.startsWith('g-') && item !== 'g-phone') || '';
    if (name !== lastClassGesture) { lastClassGesture = name; setGesture(name ? name.slice(2) : 'idle'); }
  }
  function maybeWander(dt) {
    if (presence && presence.mode === 'compact') { idleSeconds = 0; return; }
    if (attending() || pending || activity !== 'none' || motionState.status !== 'idle') { idleSeconds = 0; return; }
    idleSeconds += dt;
    if (idleSeconds < nextWander) return;
    const name = ambientAnchors[Math.floor((styleIndex * 1.7) % ambientAnchors.length)];
    nextWander = 12 + (styleIndex % 5) * 2.4;
    moveTo(name);
  }
  function frame(milliseconds) {
    frameHandle = null;
    if (!active() || reducedMedia.matches) { lastFrame = null; return; }
    try {
      const now = milliseconds / 1000;
      const dt = lastFrame == null ? 0 : Math.max(0, Math.min(.1, now - lastFrame));
      lastFrame = now;
      clock += dt;
      place();
      dispatchPending();
      maybeWander(dt);
      if (presence.mode === 'room') motionState = motion.update(dt, {faceViewer: attending()});
      for (const event of motionState.events || []) if (pending && event.id === pending.id) settlePending(event.outcome === 'arrived');
      poseState = gait.update(dt, presentation(dt), affect());
      draw(dt);
      scheduleFrame();
    } catch (error) { fail(error); }
  }
  function parkReduced() {
    if (phase !== 'ready') return;
    try {
      motionState = motion.update(.001, {reducedMotion: true, faceViewer: attending()});
      poseState = gait.update(.001, presentation(.001), {reducedMotion: true});
      draw();
    } catch (error) { fail(error); }
  }
  function syncLoop() {
    cancelFrame();
    if (phase === 'failed') syncFallbackMotion();
    if (active()) { dispatchPending(); scheduleFrame(); }
    publishLocomotion();
  }
  function onReducedChange() {
    if (!alive()) return;
    if (reducedMedia.matches) { cancelFrame(); stopWalking(); setGesture('idle', 0); parkReduced(); }
    else syncLoop();
  }
  function onPageHide(event) {
    if (event.persisted) { suspended = true; syncLoop(); }
    else destroy();
  }
  function onPageShow() { if (alive() || phase === 'failed') { suspended = false; resize(); syncLoop(); } }
  function clearLoad() {
    clearTimeout(loadTimer);
    atlas.removeEventListener('load', start);
    atlas.removeEventListener('error', onAtlasError);
  }
  function cleanup() {
    clearLoad(); cancelFrame(); stopWalking();
    if (observer) observer.disconnect();
    if (layoutObserver) layoutObserver.disconnect();
    if (resizeObserver) resizeObserver.disconnect();
    window.removeEventListener('resize', resize);
    document.removeEventListener('scroll', resize, true);
    if (window.visualViewport) {
      window.visualViewport.removeEventListener('resize', resize);
      window.visualViewport.removeEventListener('scroll', resize);
    }
    window.removeEventListener('pointermove', onPointerGaze);
    window.removeEventListener('blur', resetPointerGaze);
    window.removeEventListener('pagehide', onPageHide);
    window.removeEventListener('pageshow', onPageShow);
    document.removeEventListener('visibilitychange', syncLoop);
    if (reducedMedia.removeEventListener) reducedMedia.removeEventListener('change', onReducedChange);
    else if (reducedMedia.removeListener) reducedMedia.removeListener(onReducedChange);
    if (renderer) { try { renderer.destroy(); } catch (_) { /* already lost */ } }
    renderer = null;
    for (const {node, parent, next} of originalParents) if (parent) parent.insertBefore(node, next && next.parentNode === parent ? next : null);
    host.hidden = true;
    avatar.classList.remove('integrated-rig-ready', 'rig-ready', 'walking', 'fallback-presence', 'motion-paused');
    for (const key of ['--x', '--y', '--zoe-hit-height', '--zoe-hit-width']) avatar.style.removeProperty(key);
    for (const key of ['x', 'y', 'width', 'height']) avatar.style.removeProperty(`--zoe-fallback-${key}`);
    attention.clear();
    window.ZoeIntegratedRigActive = false;
  }
  function fail(error) {
    if (!alive()) return;
    phase = 'failed'; cleanup();
    avatar.dataset.rig = 'legacy-fallback';
    startFallbackPresence();
    console.warn('Integrated Zoe rig unavailable; using legacy renderer.', error);
    if (window.ZoeStartLegacyRig) window.ZoeStartLegacyRig();
    syncFallbackMotion();
  }
  function onAtlasError() { fail(new Error('Painted artwork could not be loaded.')); }
  function destroy() {
    if (!alive() && phase !== 'failed') return;
    if (window.ZoeMeshRig && typeof window.ZoeMeshRig.destroy === 'function') window.ZoeMeshRig.destroy();
    phase = 'disposed'; cleanup();
    avatar.dataset.rig = 'static-fallback';
  }
  function start() {
    if (phase !== 'loading') return;
    clearLoad();
    try {
      motion = window.ZoeRoomMotion.createMotion({position: anchors.center});
      gait = window.ZoeGaitPose.createGait();
      motionState = motion.snapshot();
      poseState = gait.reset(motionState.position);
      renderer = window.ZoeCharacter.createRenderer({canvas, atlas});
      phase = 'ready';
      for (const {node} of originalParents) host.appendChild(node);
      host.hidden = false;
      resize(); // Reveal the painted canvas only after a successful first draw.
      if (phase !== 'ready') return;
      avatar.classList.add('integrated-rig-ready', 'rig-ready');
      avatar.dataset.rig = 'painted-room-v0.4.2';
      readSemanticState();
      observer = new MutationObserver(readSemanticState);
      observer.observe(avatar, {attributes: true, attributeFilter: ['class']});
      resizeObserver = typeof ResizeObserver === 'function' ? new ResizeObserver(resize) : null;
      if (resizeObserver) {
        resizeObserver.observe(stage);
        if (home) resizeObserver.observe(home);
        const chat = document.getElementById('chatForm');
        if (chat) resizeObserver.observe(chat);
      }
      layoutObserver = new MutationObserver(resize);
      if (home) layoutObserver.observe(home, {attributes: true, attributeFilter: ['class']});
      window.addEventListener('resize', resize);
      document.addEventListener('scroll', resize, {capture: true, passive: true});
      if (window.visualViewport) {
        window.visualViewport.addEventListener('resize', resize);
        window.visualViewport.addEventListener('scroll', resize);
      }
      if (reducedMedia.matches) parkReduced();
      dispatchPending(); scheduleFrame();
    } catch (error) { fail(error); }
  }
  window.ZoeMotionRig = {
    moveTo, moveToPoint, walkTo: moveToPoint, stopWalking,
    lookAtViewer() { setFaceViewer(true); }, setFaceViewer,
    setPaused(value) { if (alive() || phase === 'failed') { paused = value === true; syncLoop(); } },
    setActivity(value) { if (alive()) activity = value === 'phone' ? 'phone' : 'none'; },
    setAffect(value) { if (alive() && value && Object.hasOwn(moodSignals, value.emotion)) mood = value.emotion; },
    setGesture,
    setCharacterHints,
    setLookTarget,
    lookAtElement,
    refreshLayout: resize,
    isMoving: () => !!isMoving(),
    avoidRect(box, padding = 14) {
      if ((phase !== 'ready' && phase !== 'failed') || !presence || presence.mode !== 'compact' || !box
          || !['left', 'top', 'width', 'height'].every(key => Number.isFinite(box[key]))
          || box.width <= 0 || box.height <= 0) return false;
      padding = Number.isFinite(padding) ? Math.max(0, padding) : 14;
      const overlap = candidate => {
        const f = candidate.frame;
        return Math.max(0, Math.min(f.right + padding, box.left + box.width) - Math.max(f.left - padding, box.left))
          * Math.max(0, Math.min(f.bottom + padding, box.top + box.height) - Math.max(f.top - padding, box.top));
      };
      const otherSide = dockSide === 'left' ? 'right' : 'left';
      const other = window.ZoePresenceLayout.compute({...layoutInput, position: phase === 'failed' ? anchors.center : motionState.position,
        secondary: phase === 'failed' || layoutInput.secondary, previousMode: presence.mode, side: otherSide});
      // Compare both fixed docking positions so repeated observer notifications
      // cannot bounce Zoe between sides when a large overlay covers both.
      if (overlap(other) >= overlap(presence)) return false;
      dockSide = otherSide;
      resize();
      return true;
    },
    screenToRoom(x, y) {
      if (phase !== 'ready' || !metrics || metrics.fit <= 0 || presence.mode !== 'room' || !Number.isFinite(x) || !Number.isFinite(y)) return null;
      return window.ZoeCharacter.unproject((x - metrics.ox) / metrics.fit, (y - metrics.oy) / metrics.fit);
    },
    dragDestination(position, dx, dy) {
      if (phase !== 'ready' || !position || !metrics || metrics.fit <= 0 || presence.mode !== 'room' || !Number.isFinite(dx) || !Number.isFinite(dy)) return null;
      const p = window.ZoeCharacter.project(position);
      return window.ZoeCharacter.unproject(p.x + dx / metrics.fit, p.y + dy / metrics.fit);
    },
    snapshot() {
      return JSON.parse(JSON.stringify({ready: phase === 'ready', phase, paused, suspended,
        motion: motionState, pose: poseState, gaze: gazeState, presence, mood, activity, faceViewer: attending(),
        attentionSources: [...attention], clock, gesture, gestureOffset,
        pendingDestination: pending ? pending.destination : null}));
    },
    destroy,
  };
  window.addEventListener('pointermove', onPointerGaze, {passive: true});
  window.addEventListener('blur', resetPointerGaze);
  window.addEventListener('pagehide', onPageHide);
  window.addEventListener('pageshow', onPageShow);
  document.addEventListener('visibilitychange', syncLoop);
  if (reducedMedia.addEventListener) reducedMedia.addEventListener('change', onReducedChange);
  else if (reducedMedia.addListener) reducedMedia.addListener(onReducedChange);
  if (atlas.complete) { if (atlas.naturalWidth) start(); else onAtlasError(); }
  else {
    atlas.addEventListener('load', start, {once: true});
    atlas.addEventListener('error', onAtlasError, {once: true});
    loadTimer = setTimeout(() => fail(new Error('Painted artwork load timed out.')), 10000);
  }
})();
