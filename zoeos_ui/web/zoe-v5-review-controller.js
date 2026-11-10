/* Opt-in, read-only ZoeOS motion bridge to the isolated v5 review iframe. */
(() => {
  'use strict';
  const api = window.ZoeV5MotionBridge;
  const iframe = document.getElementById('zoeV5Preview');
  const button = document.getElementById('zoeV5Connect');
  const status = document.getElementById('zoeV5ConnectionStatus');
  if (!api || !iframe || !button || !status) return;
  let channel = null, timer = null, connected = false, loaded = false, lastReply = 0;
  const requestId = `v5-${Math.random().toString(36).slice(2)}`;
  const statusText = value => { status.textContent = value; };
  const stop = () => {
    connected = false;
    if (timer !== null) clearInterval(timer);
    timer = null;
    if (channel) channel.close();
    channel = null;
    button.textContent = 'Connect to running ZoeOS';
    statusText('Disconnected. The original manual review controls remain available.');
  };
  iframe.addEventListener('load', () => { loaded = true; });
  iframe.addEventListener('error', () => statusText('Rig preview could not be loaded. Stage the verified v5 archive first.'));
  button.addEventListener('click', async () => {
    if (connected) { stop(); return; }
    if (typeof BroadcastChannel !== 'function') { statusText('This browser does not support cross-tab review.'); return; }
    button.disabled = true;
    try {
      // The repository intentionally does not contain the original artwork.
      // A prior checksum-verified local staging step must provide the preview.
      const response = await fetch('/assets/experimental/zoe-rig-v5/manifest.json', {cache:'no-store'});
      if (!response.ok) throw new Error('manifest_missing');
      const manifest = await response.json();
      if (manifest.version !== '5.00.00' || !manifest.patch?.review_bridge_preview_sha256)
        throw new Error('review_bridge_not_staged');
    } catch (_) {
      statusText('v5 artwork or review receiver not installed. Run the verified v5 importer first.');
      button.disabled = false;
      return;
    }
    button.disabled = false;
    channel = new BroadcastChannel(api.CHANNEL);
    connected = true;
    lastReply = 0;
    button.textContent = 'Disconnect review bridge';
    statusText('Connecting: keep the main ZoeOS page open in another tab.');
    channel.onmessage = event => {
      const msg = event.data;
      if (!connected || !msg || msg.type !== 'state' || msg.version !== 1
          || msg.requestId !== requestId) return;
      lastReply = Date.now();
      if (!msg.state) { statusText('ZoeOS is open but its active rig is not ready.'); return; }
      const pose = api.poseFromState(msg.state);
      if (loaded && iframe.contentWindow) {
        iframe.contentWindow.postMessage({type:'zoe-v5-review-pose', version: 1, pose}, '*');
      }
      const contacts = msg.state.feet;
      const footStatus = !contacts ? 'contact data unavailable'
        : `L ${contacts.left.contact ? 'planted' : 'lifted'}, R ${contacts.right.contact ? 'planted' : 'lifted'}`;
      statusText(`Live ${msg.state.moving ? 'walk' : 'idle'} · ${footStatus} · ${msg.state.gesture}; main avatar unchanged.`);
    };
    timer = setInterval(() => {
      if (lastReply && Date.now() - lastReply > 2000) statusText('Connection lost: check the main ZoeOS tab.');
      if (!lastReply) statusText('Connecting: keep the main ZoeOS page open in another tab.');
      channel.postMessage({type:'request', version: 1, requestId});
    }, 140);
    channel.postMessage({type:'request', version: 1, requestId});
  });
  window.addEventListener('pagehide', stop, {once: true});
})();
