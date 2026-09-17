/* Pure viewport placement; no timers, rendering, or second character instance. */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory(require('./character-renderer.js'));
  else root.ZoePresenceLayout = factory(root.ZoeCharacter);
})(typeof globalThis !== 'undefined' ? globalThis : this, function (character) {
  'use strict';
  function rect(input = {}) {
    const value = (name, fallback) => Number.isFinite(input[name]) ? input[name] : fallback;
    const left = value('left', 0), top = value('top', 0);
    const width = Math.max(0, value('width', 0)), height = Math.max(0, value('height', 0));
    return {left, top, width, height, right: left + width, bottom: top + height};
  }
  function compute({stage, viewport, obstacles = [], position, secondary = false, previousMode, side = 'right'}) {
    const room = rect(stage), view = rect(viewport);
    const inset = Math.min(10, view.width / 10, view.height / 10);
    let bottom = view.bottom - inset;
    let left = view.left + inset, right = view.right - inset;
    for (const input of obstacles) {
      const obstacle = rect(input);
      if (obstacle.height > obstacle.width && obstacle.width > 0 && obstacle.width < view.width * .45 &&
          obstacle.top < view.bottom && obstacle.bottom > view.top) {
        if (obstacle.left <= view.left + inset && obstacle.right > view.left) left = Math.max(left, obstacle.right + inset);
        if (obstacle.right >= view.right - inset && obstacle.left < view.right) right = Math.min(right, obstacle.left - inset);
      }
      // Only horizontal chat/navigation bars reserve the lower viewport.
      if (obstacle.width > obstacle.height && obstacle.height > 0 &&
          obstacle.right > view.left && obstacle.left < view.right &&
          obstacle.top > view.top + inset && obstacle.top < view.bottom && obstacle.bottom > view.top) {
        bottom = Math.min(bottom, obstacle.top - inset);
      }
    }
    const safe = rect({left, top: view.top + inset,
      width: Math.max(1, right - left), height: Math.max(1, bottom - view.top - inset)});
    const projected = character.project(position);
    const roomLayout = character.layoutFor(room.width, room.height, position);
    roomLayout.ox += room.left; roomLayout.oy += room.top;
    const body = roomLayout.bodyHeight * roomLayout.fit;
    const feet = {x: roomLayout.ox + projected.x * roomLayout.fit, y: roomLayout.oy + projected.y * roomLayout.fit};
    const margin = previousMode === 'compact' ? 12 : 0;
    const visible = feet.x - body * .36 >= safe.left + margin && feet.x + body * .36 <= safe.right - margin &&
      feet.y - body * 1.12 >= safe.top + margin && feet.y + 10 <= safe.bottom - margin;
    const fitsRoom = room.width >= (previousMode === 'compact' ? 292 : 280) && room.height >= 260;
    const compact = secondary || !fitsRoom || !visible;
    if (!compact) return {mode: 'room', reason: 'room-visible', safe, layout: roomLayout, frame: room};
    // Leave room above the character for speech; all values are CSS pixels.
    const controls = safe.height >= 120 && safe.width >= 160;
    const controlsHeight = controls ? 48 : 0;
    const height = Math.min(210, (safe.height - controlsHeight) * .72), width = Math.min(144, safe.width, height * .72);
    const frame = rect({left: side === 'left' ? safe.left : safe.right - width,
      top: safe.bottom - controlsHeight - height, width, height});
    const layout = character.layoutFor(width, height, position, true);
    layout.ox += frame.left; layout.oy += frame.top;
    return {mode: 'compact', reason: secondary ? 'workspace' : !fitsRoom ? 'small-room' : 'room-out-of-view', safe, layout, frame, controls};
  }
  return {compute};
});
