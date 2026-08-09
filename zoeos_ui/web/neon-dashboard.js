(() => {
  const $$ = (q, r = document) => [...r.querySelectorAll(q)];
  const $ = (q, r = document) => r.querySelector(q);

  const moodPercent = $('#moodPercent');
  const moodText = $('#moodText');
  const moodScores = { happy: 78, playful: 84, curious: 71, annoyed: 42, sad: 31 };

  $$('.mood-strip [data-mood]').forEach((button) => {
    button.addEventListener('click', () => {
      $$('.mood-strip [data-mood]').forEach((item) => item.classList.toggle('active', item === button));
      const mood = button.dataset.mood;
      if (moodPercent) moodPercent.textContent = `${moodScores[mood] ?? 70}%`;
      if (moodText) moodText.textContent = `${mood[0].toUpperCase()}${mood.slice(1)} · present`;
      fetch('/api/avatar/event', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ event_type: mood === 'playful' ? 'private_smile' : mood }),
      }).catch(() => {});
    });
  });

  const outfits = $$('.outfit');
  let outfitIndex = 0;
  function selectOutfit(index) {
    if (!outfits.length) return;
    outfitIndex = (index + outfits.length) % outfits.length;
    outfits.forEach((item, i) => item.classList.toggle('active', i === outfitIndex));
    const name = outfits[outfitIndex].dataset.outfit || 'outfit';
    const bubble = $('#speechBubble');
    if (bubble) {
      bubble.textContent = `${name} selected. I’ll keep my Zoe identity locked while styling changes.`;
      bubble.hidden = false;
      setTimeout(() => { bubble.hidden = true; }, 2600);
    }
  }
  outfits.forEach((item, index) => item.addEventListener('click', () => selectOutfit(index)));
  $('#wardrobeCycle')?.addEventListener('click', () => selectOutfit(outfitIndex + 1));

  let playing = true;
  $('#musicToggle')?.addEventListener('click', (event) => {
    playing = !playing;
    event.currentTarget.textContent = playing ? 'Ⅱ' : '▶';
    $('.music-card')?.classList.toggle('music-paused', !playing);
  });
  $('#musicHeart')?.addEventListener('click', (event) => event.currentTarget.classList.toggle('liked'));

  $$('.note-item').forEach((button) => button.addEventListener('click', () => button.classList.toggle('done')));

  const micQuick = $('#micQuick');
  const micBtn = $('#micBtn');
  micQuick?.addEventListener('click', () => micBtn?.click());

  const taskButton = $('.tasks-card > button');
  taskButton?.addEventListener('dblclick', () => {
    const count = $('.task-count');
    if (!count) return;
    const value = Math.max(0, Number(count.textContent || 0) - 1);
    count.textContent = String(value);
  });

  selectOutfit(0);
})();
