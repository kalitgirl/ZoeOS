(() => {
  'use strict';
  const avatar = document.getElementById('zoeAvatar');
  const label = document.getElementById('rigState');
  if (!avatar || !label) return;

  const locomotionProperties = new Set(['left', 'top']);
  const activeTransitions = new Set();
  let locomotionEpoch = 0;

  const updateRigLabel = () => {
    label.textContent = avatar.dataset.rig || (avatar.classList.contains('rig-ready') ? 'mesh' : 'loading');
  };

  const publishLocomotionState = (moving) => {
    avatar.dataset.locomotion = moving ? 'moving' : 'idle';
  };

  const ensureWalkingClass = () => {
    if (activeTransitions.size && !avatar.classList.contains('walking')) {
      avatar.classList.add('walking');
    }
  };

  const clearUnownedWalkingAfterPaint = () => {
    if (!avatar.classList.contains('walking') || activeTransitions.size) return;
    const epoch = locomotionEpoch;
    requestAnimationFrame(() => {
      requestAnimationFrame(() => {
        if (epoch !== locomotionEpoch || activeTransitions.size) return;
        avatar.classList.remove('walking');
        publishLocomotionState(false);
      });
    });
  };

  const transitionStarted = (event) => {
    if (event.target !== avatar || !locomotionProperties.has(event.propertyName)) return;
    locomotionEpoch += 1;
    activeTransitions.add(event.propertyName);
    publishLocomotionState(true);
    ensureWalkingClass();
  };

  const transitionFinished = (event) => {
    if (event.target !== avatar || !locomotionProperties.has(event.propertyName)) return;
    activeTransitions.delete(event.propertyName);
    const epoch = ++locomotionEpoch;
    requestAnimationFrame(() => {
      if (epoch !== locomotionEpoch || activeTransitions.size) return;
      avatar.classList.remove('walking');
      publishLocomotionState(false);
    });
  };

  avatar.addEventListener('transitionrun', transitionStarted);
  avatar.addEventListener('transitionend', transitionFinished);
  avatar.addEventListener('transitioncancel', transitionFinished);

  new MutationObserver(() => {
    updateRigLabel();
    if (activeTransitions.size) {
      ensureWalkingClass();
    } else {
      clearUnownedWalkingAfterPaint();
    }
  }).observe(avatar, {
    attributes: true,
    attributeFilter: ['data-rig', 'class'],
  });

  window.ZoeLocomotionState = Object.freeze({
    isMoving: () => activeTransitions.size > 0,
    activeProperties: () => [...activeTransitions].sort(),
  });

  publishLocomotionState(false);
  updateRigLabel();
})();
