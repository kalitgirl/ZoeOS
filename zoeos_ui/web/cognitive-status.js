(() => {
  'use strict';

  const $ = (selector) => document.querySelector(selector);
  const cognitiveMode = $('#cognitiveMode');
  const providerPill = $('#providerPill');
  const cognitiveProviderStatus = $('#cognitiveProviderStatus');
  const avatarRigStatus = $('#avatarRigStatus');
  const forgeHealthMini = $('#forgeHealthMini');
  const learningStatus = $('#learningStatus');
  const skillConnectionCount = $('#skillConnectionCount');
  const skillConnectionList = $('#skillConnectionList');
  const sessionMessages = $('#sessionMessages');
  const sessionProvider = $('#sessionProvider');
  const sessionLearning = $('#sessionLearning');
  const providerStat = $('#providerStat');
  const ledgerStat = $('#ledgerStat');
  const zoeActivity = $('#zoeActivity');
  const avatarState = $('#avatarState');
  const avatar = $('#zoeAvatar');
  const chatForm = $('#chatForm');

  let refreshTimer;

  function setClass(node, state) {
    if (!node) return;
    node.classList.remove('ready', 'limited', 'failed');
    if (state) node.classList.add(state);
  }

  function providerLabel(transport = {}) {
    const provider = String(transport.provider || 'unconfigured');
    if (provider === 'local_fallback') return 'Local fallback';
    if (provider === 'openai_responses') {
      return transport.model ? `OpenAI · ${transport.model}` : 'OpenAI Responses';
    }
    return provider.replaceAll('_', ' ');
  }

  function updateAvatarState() {
    if (avatarRigStatus && avatar) {
      const rig = avatar.dataset.rig || ($('#rigState')?.textContent || 'loading');
      avatarRigStatus.textContent = rig === 'mesh' ? 'WebGL mesh' : rig.replaceAll('-', ' ');
      setClass(avatarRigStatus, rig === 'mesh' ? 'ready' : (rig.includes('fallback') ? 'limited' : ''));
    }
    if (zoeActivity && avatarState) {
      zoeActivity.childNodes[0].nodeValue = avatarState.textContent || 'idle';
    }
  }

  function renderSkills(cognitive = {}) {
    if (!skillConnectionList) return;
    const registered = Array.isArray(cognitive.registered_skills) ? cognitive.registered_skills : [];
    const bindings = cognitive.executor_bindings || {};
    const connected = Object.values(bindings).filter((value) => value && value.executor_connected).length;
    if (skillConnectionCount) skillConnectionCount.textContent = `${connected}/${registered.length} connected`;

    skillConnectionList.replaceChildren();
    if (!registered.length) {
      const row = document.createElement('p');
      row.textContent = 'No registered skills reported.';
      skillConnectionList.appendChild(row);
      return;
    }

    registered.forEach((skillId) => {
      const binding = bindings[skillId];
      const row = document.createElement('p');
      const title = document.createElement('b');
      title.textContent = skillId;
      row.appendChild(title);
      const status = document.createElement('span');
      if (!binding || !binding.executor_connected) {
        status.textContent = 'Registered · ChatBox executor not connected';
        status.className = 'registered';
      } else if (!binding.healthy) {
        status.textContent = 'Connected · health check not passing';
        status.className = 'blocked';
      } else {
        status.textContent = 'Connected · ready for execution preflight';
        status.className = 'connected';
      }
      row.appendChild(status);
      skillConnectionList.appendChild(row);
    });
  }

  async function readJson(url) {
    const response = await fetch(url, { cache: 'no-store' });
    let payload = {};
    try {
      payload = await response.json();
    } catch (_error) {
      payload = { ok: false, error: 'invalid_json' };
    }
    payload.__http_ok = response.ok;
    return payload;
  }

  async function refreshRuntimeStatus() {
    clearTimeout(refreshTimer);
    const [stateResult, cognitiveResult, forgeResult] = await Promise.allSettled([
      readJson('/api/state'),
      readJson('/api/cognitive/health'),
      readJson('/api/zoeforge/health?job_id=zoe-nautical-v1'),
    ]);

    const state = stateResult.status === 'fulfilled' ? stateResult.value : null;
    const cognitive = cognitiveResult.status === 'fulfilled' ? cognitiveResult.value : null;
    const forge = forgeResult.status === 'fulfilled' ? forgeResult.value : null;

    if (cognitive) {
      const transport = cognitive.transport || {};
      const label = providerLabel(transport);
      const limited = transport.provider === 'local_fallback' || transport.limited === true;
      const failed = transport.ok === false && !limited;
      const statusClass = failed ? 'failed' : (limited ? 'limited' : 'ready');

      if (cognitiveMode) cognitiveMode.textContent = label;
      if (providerPill) {
        providerPill.textContent = `Core: ${label}`;
        setClass(providerPill, statusClass);
      }
      if (cognitiveProviderStatus) {
        cognitiveProviderStatus.textContent = label;
        setClass(cognitiveProviderStatus, statusClass);
      }
      if (providerStat) providerStat.childNodes[0].nodeValue = label;
      if (sessionProvider) sessionProvider.textContent = `Cognitive provider: ${label}`;

      renderSkills(cognitive);

      const learning = cognitive.execution_learning || {};
      const verification = learning.verification || {};
      const summary = learning.summary || {};
      if (verification.ok) {
        const count = Number(summary.record_count ?? verification.record_count ?? 0);
        if (learningStatus) {
          learningStatus.textContent = `${count} verified receipts`;
          setClass(learningStatus, 'ready');
        }
        if (ledgerStat) ledgerStat.childNodes[0].nodeValue = `${count} verified`;
        if (sessionLearning) sessionLearning.textContent = `Execution ledger: ${count} verified receipts`;
      } else {
        if (learningStatus) {
          learningStatus.textContent = 'Integrity check failed';
          setClass(learningStatus, 'failed');
        }
        if (ledgerStat) ledgerStat.childNodes[0].nodeValue = 'check failed';
        if (sessionLearning) sessionLearning.textContent = 'Execution ledger: integrity check failed';
      }
    } else {
      if (cognitiveMode) cognitiveMode.textContent = 'Cognitive API unavailable';
      if (providerPill) {
        providerPill.textContent = 'Core: unavailable';
        setClass(providerPill, 'failed');
      }
      if (cognitiveProviderStatus) {
        cognitiveProviderStatus.textContent = 'Unavailable';
        setClass(cognitiveProviderStatus, 'failed');
      }
    }

    if (forgeHealthMini) {
      if (forge && forge.ok) {
        forgeHealthMini.textContent = 'GPU backend ready';
        setClass(forgeHealthMini, 'ready');
      } else {
        forgeHealthMini.textContent = forge ? 'Not ready' : 'Unavailable';
        setClass(forgeHealthMini, forge ? 'limited' : 'failed');
      }
    }

    if (state && sessionMessages) {
      const messages = Array.isArray(state.messages) ? state.messages.length : 0;
      sessionMessages.textContent = `${messages} recent message${messages === 1 ? '' : 's'}`;
    }

    updateAvatarState();
    refreshTimer = setTimeout(refreshRuntimeStatus, 15000);
  }

  if (avatar) {
    new MutationObserver(updateAvatarState).observe(avatar, {
      attributes: true,
      attributeFilter: ['data-rig', 'class'],
    });
  }
  if (avatarState) {
    new MutationObserver(updateAvatarState).observe(avatarState, {
      characterData: true,
      childList: true,
      subtree: true,
    });
  }
  if (chatForm) {
    chatForm.addEventListener('submit', () => {
      setTimeout(refreshRuntimeStatus, 900);
    });
  }

  updateAvatarState();
  refreshRuntimeStatus().catch(() => {
    if (providerPill) {
      providerPill.textContent = 'Core: status error';
      setClass(providerPill, 'failed');
    }
  });
})();
