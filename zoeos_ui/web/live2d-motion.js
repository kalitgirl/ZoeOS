/* Playback support for authored Cubism motion3 parameter curves.
 * This module does not author a rig, create motions, or replace Cubism Core.
 * Model/PartOpacity curves and SDK effect/physics handling require the SDK.
 * The host owns its clock and applies returned values through its real model.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.ZoeLive2DMotion = factory();
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';
  const MAX_POINTS = 100000, MAX_EVENTS = 10000;
  const clamp = (value, low, high) => Math.max(low, Math.min(high, value));
  const easing = value => .5 - .5 * Math.cos(Math.PI * clamp(value, 0, 1));
  const number = (value, label, minimum = -Infinity) => {
    if (!Number.isFinite(value) || value < minimum) throw new TypeError(`${label} must be finite and at least ${minimum}`);
    return value;
  };
  const integer = (value, label, maximum) => {
    number(value, label, 0);
    if (!Number.isInteger(value) || value > maximum) throw new TypeError(`${label} must be an integer no greater than ${maximum}`);
    return value;
  };
  const bool = (value, label) => {
    if (typeof value !== 'boolean') throw new TypeError(`${label} must be boolean`);
    return value;
  };
  const text = (value, label) => {
    if (typeof value !== 'string' || !value.length) throw new TypeError(`${label} must be a nonempty string`);
    return value;
  };
  const object = (value, label) => {
    if (!value || typeof value !== 'object' || Array.isArray(value)) throw new TypeError(`${label} must be an object`);
    return value;
  };
  function freeze(value) {
    if (value && typeof value === 'object') { Object.values(value).forEach(freeze); Object.freeze(value); }
    return value;
  }
  function ids(value, required = false) {
    if (value === undefined && !required) return null;
    if (!Array.isArray(value) || (required && !value.length)) throw new TypeError('parameterIds must enumerate the real model parameters');
    const result = new Set();
    value.forEach(id => { text(id, 'parameter ID'); if (result.has(id)) throw new TypeError(`Duplicate parameter ID: ${id}`); result.add(id); });
    return result;
  }
  function fade(value, fallback, label) {
    if (value === undefined || value === -1) return fallback;
    return number(value, label, 0);
  }
  function utf8Size(value) {
    let count = 0;
    for (const character of value) { const code = character.codePointAt(0); count += code < 0x80 ? 1 : code < 0x800 ? 2 : code < 0x10000 ? 3 : 4; }
    return count;
  }

  function validateMotion(document, options = {}) {
    object(document, 'motion'); object(options, 'options');
    if (document.Version !== 3) throw new TypeError('Expected Cubism motion3 Version 3');
    const meta = object(document.Meta, 'Meta'), parameterIds = ids(options.parameterIds);
    const duration = number(meta.Duration, 'Meta.Duration', 0);
    if (!duration) throw new TypeError('Meta.Duration must be greater than zero');
    const fps = number(meta.Fps, 'Meta.Fps', 0);
    if (!fps) throw new TypeError('Meta.Fps must be greater than zero');
    const loop = bool(meta.Loop, 'Meta.Loop');
    const restricted = bool(meta.AreBeziersRestricted, 'Meta.AreBeziersRestricted');
    const expectedCurves = integer(meta.CurveCount, 'Meta.CurveCount', MAX_POINTS);
    const expectedSegments = integer(meta.TotalSegmentCount, 'Meta.TotalSegmentCount', MAX_POINTS);
    const expectedPoints = integer(meta.TotalPointCount, 'Meta.TotalPointCount', MAX_POINTS);
    if (!Array.isArray(document.Curves) || document.Curves.length !== expectedCurves) throw new TypeError('Meta.CurveCount does not match Curves');
    if (!expectedCurves) throw new TypeError('A parameter motion needs at least one curve');
    const fadeIn = fade(document.FadeInTime, 1, 'FadeInTime');
    const fadeOut = fade(document.FadeOutTime, 1, 'FadeOutTime');
    let segmentCount = 0, pointCount = 0;
    const curveIds = new Set();
    const curves = document.Curves.map((source, index) => {
      object(source, `Curves[${index}]`);
      if (source.Target !== 'Parameter') throw new TypeError(`Unsupported motion target: ${source.Target}; this player supports Parameter curves only`);
      const id = text(source.Id, `Curves[${index}].Id`);
      if (curveIds.has(id)) throw new TypeError(`Duplicate curve for parameter: ${id}`);
      curveIds.add(id);
      if (parameterIds && !parameterIds.has(id)) throw new TypeError(`Motion references a missing real model parameter: ${id}`);
      const values = source.Segments;
      if (!Array.isArray(values) || values.length < 5 || values.length > MAX_POINTS * 7) throw new TypeError(`Invalid Segments for ${id}`);
      let cursor = 0;
      function point() {
        if (cursor + 2 > values.length) throw new TypeError(`Truncated segment for ${id}`);
        const result = {time: number(values[cursor++], `${id} point time`, 0), value: number(values[cursor++], `${id} point value`)};
        if (result.time > duration) throw new TypeError(`Curve ${id} exceeds Meta.Duration`);
        pointCount++;
        return result;
      }
      const start = point(), segments = [];
      let previous = start;
      while (cursor < values.length) {
        const type = values[cursor++];
        if (!Number.isInteger(type) || type < 0 || type > 3) throw new TypeError(`Unknown segment type for ${id}: ${type}`);
        const controls = type === 1 ? [point(), point()] : [];
        const end = point();
        if (end.time <= previous.time) throw new TypeError(`Curve ${id} segment times must strictly increase`);
        if (type === 1) {
          // Handles may cross in time while x(u) remains monotone. Requiring
          // c1 <= c2 incorrectly rejects valid exported Bezier segments.
          if (controls.some(control => control.time < previous.time || control.time > end.time)) throw new TypeError(`Curve ${id} requires Bezier control times within the segment`);
        }
        segments.push({type, start: previous, controls, end}); previous = end; segmentCount++;
        if (pointCount > MAX_POINTS || segmentCount > MAX_POINTS) throw new TypeError('Motion exceeds the supported point/segment limit');
      }
      if (!segments.length) throw new TypeError(`Curve ${id} has no segments`);
      return {id, target: 'Parameter', restricted, start, segments, fadeIn: fade(source.FadeInTime, fadeIn, `${id}.FadeInTime`), fadeOut: fade(source.FadeOutTime, fadeOut, `${id}.FadeOutTime`)};
    });
    if (segmentCount !== expectedSegments || pointCount !== expectedPoints) throw new TypeError('Motion segment/point totals do not match Meta counts');
    const sourceEvents = document.UserData === undefined ? [] : document.UserData;
    const expectedEvents = integer(meta.UserDataCount === undefined ? 0 : meta.UserDataCount, 'Meta.UserDataCount', MAX_EVENTS);
    const expectedEventSize = integer(meta.TotalUserDataSize === undefined ? 0 : meta.TotalUserDataSize, 'Meta.TotalUserDataSize', MAX_POINTS * 100);
    if (!Array.isArray(sourceEvents) || sourceEvents.length !== expectedEvents) throw new TypeError('Meta.UserDataCount does not match UserData');
    let previousEventTime = -1, eventSize = 0;
    const events = sourceEvents.map((source, index) => {
      object(source, `UserData[${index}]`);
      const time = number(source.Time, `UserData[${index}].Time`, 0);
      if (time > duration || time < previousEventTime) throw new TypeError('UserData times must be ordered and within Meta.Duration');
      previousEventTime = time;
      const value = text(source.Value, `UserData[${index}].Value`); eventSize += utf8Size(value);
      return {time, value};
    });
    if (eventSize !== expectedEventSize) throw new TypeError('Meta.TotalUserDataSize does not match UTF-8 UserData values');
    return freeze({duration, fps, loop, restricted, fadeIn, fadeOut, curves, events});
  }

  const cubic = (a, b, c, d, u) => { const v = 1 - u; return v * v * v * a + 3 * v * v * u * b + 3 * v * u * u * c + u * u * u * d; };
  function sampleCurve(curve, time) {
    number(time, 'sample time');
    if (time < curve.start.time) return curve.start.value;
    const last = curve.segments[curve.segments.length - 1];
    if (time >= last.end.time) return last.end.value;
    // At a shared endpoint, use the following segment. This matters for an
    // inverse step, which changes to its end value immediately at its start.
    const segment = curve.segments.find(item => time < item.end.time);
    const {start, end, controls, type} = segment;
    if (type === 2) return start.value;
    if (type === 3) return end.value;
    const fraction = clamp((time - start.time) / (end.time - start.time), 0, 1);
    if (type === 0) return start.value + (end.value - start.value) * fraction;
    // Restricted exports use elapsed fraction as u. Their stored time handles
    // may be rounded to frames, so exact thirds are not a validation rule.
    if (curve.restricted) return cubic(start.value, controls[0].value, controls[1].value, end.value, fraction);
    // Bezier time handles are not necessarily uniform. Invert x(u) before
    // evaluating y(u); using elapsed fraction as u changes the authored curve.
    let low = 0, high = 1;
    for (let iteration = 0; iteration < 52; iteration++) {
      const middle = (low + high) / 2;
      const curveTime = cubic(start.time, controls[0].time, controls[1].time, end.time, middle);
      if (curveTime === time) return cubic(start.value, controls[0].value, controls[1].value, end.value, middle);
      if (curveTime < time) low = middle;
      else high = middle;
    }
    return cubic(start.value, controls[0].value, controls[1].value, end.value, (low + high) / 2);
  }
  function sampleMotion(clip, elapsed, options = {}) {
    number(elapsed, 'elapsed time', 0);
    const loop = options.loop === undefined ? clip.loop : bool(options.loop, 'loop');
    const weight = options.weight === undefined ? 1 : number(options.weight, 'weight', 0);
    if (weight > 1) throw new TypeError('weight must not exceed one');
    const loopCount = loop ? Math.floor(elapsed / clip.duration) : 0;
    const time = loop ? elapsed % clip.duration : Math.min(elapsed, clip.duration);
    const cancelRemaining = options.cancelRemaining;
    if (cancelRemaining !== undefined) number(cancelRemaining, 'cancelRemaining', 0);
    return {time, loopCount, parameters: clip.curves.map(curve => {
      const fadeIn = options.fadeInTime === undefined ? curve.fadeIn : number(options.fadeInTime, 'fadeInTime', 0);
      const fadeOut = options.fadeOutTime === undefined ? curve.fadeOut : number(options.fadeOutTime, 'fadeOutTime', 0);
      const incoming = fadeIn ? easing(elapsed / fadeIn) : 1;
      const remaining = Math.min(loop ? Infinity : Math.max(0, clip.duration - elapsed), cancelRemaining === undefined ? Infinity : cancelRemaining);
      const outgoing = !fadeOut || remaining === Infinity ? 1 : easing(remaining / fadeOut);
      return {id: curve.id, value: sampleCurve(curve, time), weight: weight * incoming * outgoing};
    })};
  }

  function eventsBetween(entry, nextElapsed) {
    const result = [], clip = entry.clip;
    for (const event of clip.events) {
      const first = entry.started ? Math.floor((entry.elapsed - event.time) / clip.duration) + 1 : Math.max(0, Math.ceil(-event.time / clip.duration));
      const last = entry.loop ? Math.floor((nextElapsed - event.time) / clip.duration) : Math.min(0, Math.floor((nextElapsed - event.time) / clip.duration));
      if (last - Math.max(0, first) + 1 > MAX_EVENTS) throw new RangeError('Too many motion events in one update; use smaller time steps');
      for (let cycle = Math.max(0, first); cycle <= last; cycle++) {
        const elapsed = cycle * clip.duration + event.time;
        if ((entry.started ? elapsed > entry.elapsed : elapsed >= 0) && elapsed <= nextElapsed) result.push({motionId: entry.id, token: entry.token, time: event.time, elapsed, value: event.value});
      }
    }
    if (result.length > MAX_EVENTS) throw new RangeError('Too many motion events in one update; use smaller time steps');
    return result.sort((a, b) => a.elapsed - b.elapsed);
  }

  function createPlayer(options = {}) {
    const admitted = [...ids(options.parameterIds, true)];
    let entries = [], token = 0, disposed = false, pendingCompletions = [];
    function complete(entry, reason) {
      const result = {id: entry.id, token: entry.token, reason};
      entry.resolve({...result}); pendingCompletions.push(result);
    }
    function interrupt(entry, reason, immediate = false) {
      if (entry.ending) {
        if (immediate) { complete(entry, reason); entries = entries.filter(item => item !== entry); }
        return;
      }
      const duration = immediate ? 0 : entry.clip.fadeOut;
      if (!duration) { complete(entry, reason); entries = entries.filter(item => item !== entry); }
      else entry.ending = {reason, duration, elapsed: 0};
    }
    function play(document, settings = {}) {
      if (disposed) throw new Error('Motion player is disposed');
      const clip = validateMotion(document, {parameterIds: admitted});
      const id = text(settings.id, 'motion id');
      const loop = settings.loop === undefined ? clip.loop : bool(settings.loop, 'loop');
      const weight = settings.weight === undefined ? 1 : number(settings.weight, 'weight', 0);
      if (weight > 1) throw new TypeError('weight must not exceed one');
      // Validate everything before touching the current motion. Failed imports
      // cannot cancel a valid animation or create placeholder parameter IDs.
      [...entries].forEach(entry => interrupt(entry, 'interrupted'));
      let resolve;
      const finished = new Promise(done => { resolve = done; });
      const entry = {id, token: ++token, clip, loop, weight, elapsed: 0, started: false, ending: null, resolve};
      entries.push(entry);
      return Object.freeze({id, token: entry.token, finished});
    }
    function frame(events = []) {
      const completions = pendingCompletions; pendingCompletions = [];
      return {tracks: entries.map(entry => ({id: entry.id, token: entry.token, ending: entry.ending ? entry.ending.reason : null,
        ...sampleMotion(entry.clip, entry.elapsed, {loop: entry.loop, weight: entry.weight,
          cancelRemaining: entry.ending ? Math.max(0, entry.ending.duration - entry.ending.elapsed) : undefined})})), events, completions};
    }
    function update(dt, context = {}) {
      number(dt, 'delta time', 0);
      object(context, 'update context');
      for (const key of ['paused', 'hidden', 'reducedMotion']) if (context[key] !== undefined) bool(context[key], key);
      if (context.reducedMotion) { [...entries].forEach(entry => { complete(entry, 'reduced_motion'); }); entries = []; return frame(); }
      if (disposed || context.paused || context.hidden) return frame();
      // Prepare events before advancing anything so an oversized update cannot
      // partially mutate tracks then fail. Ending tracks no longer emit events.
      const plans = entries.map(entry => {
        const next = entry.elapsed + dt;
        if (!Number.isFinite(next)) throw new RangeError('Motion clock overflow');
        return {entry, next, events: entry.ending ? [] : eventsBetween(entry, next)};
      });
      const events = [];
      for (const plan of plans) {
        const {entry, next} = plan; entry.elapsed = next; entry.started = true; events.push(...plan.events);
        if (entry.ending) entry.ending.elapsed += dt;
      }
      const output = frame(events.sort((a, b) => a.elapsed - b.elapsed || a.token - b.token));
      // Include the terminal sample once, even with zero fade-out, so a
      // nonlooping authored pose reaches its endpoint before completion.
      entries = entries.filter(entry => {
        if (entry.ending && entry.ending.elapsed >= entry.ending.duration) { complete(entry, entry.ending.reason); return false; }
        if (!entry.loop && entry.elapsed >= entry.clip.duration) { complete(entry, entry.ending ? entry.ending.reason : 'finished'); return false; }
        return true;
      });
      output.completions.push(...pendingCompletions); pendingCompletions = [];
      return output;
    }
    function cancel(settings = {}) {
      object(settings, 'cancel options');
      const immediate = settings.immediate === undefined ? false : bool(settings.immediate, 'immediate');
      [...entries].forEach(entry => interrupt(entry, 'cancelled', immediate)); return frame();
    }
    function destroy() {
      if (!disposed) { [...entries].forEach(entry => complete(entry, 'disposed')); entries = []; disposed = true; }
      return frame();
    }
    function snapshot() { return {disposed, tracks: entries.map(entry => ({id: entry.id, token: entry.token, elapsed: entry.elapsed, loop: entry.loop, ending: entry.ending ? {...entry.ending} : null}))}; }
    return {play, update, cancel, destroy, snapshot};
  }
  return Object.freeze({validateMotion, sampleCurve, sampleMotion, createPlayer});
});
