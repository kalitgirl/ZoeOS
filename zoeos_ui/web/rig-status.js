(() => {
  'use strict';
  const avatar = document.getElementById('zoeAvatar');
  const label = document.getElementById('rigState');
  if (!avatar || !label) return;

  const update = () => {
    label.textContent = avatar.dataset.rig || (avatar.classList.contains('rig-ready') ? 'mesh' : 'loading');
  };

  new MutationObserver(update).observe(avatar, {
    attributes: true,
    attributeFilter: ['data-rig', 'class'],
  });
  update();
})();
