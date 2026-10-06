const test = require('node:test');
const assert = require('node:assert/strict');
const {validateMotion, sampleCurve, sampleMotion, createPlayer} = require('../zoeos_ui/web/live2d-motion.js');

// Tiny mathematical fixtures exercise the file format. These are not Zoe
// artwork, production animation clips, or claimed model exports.
function fixture(segments = [0, 0, 0, 2, 1], options = {}) {
  const document = {
    Version: 3, FadeInTime: 0, FadeOutTime: 0,
    Meta: {Duration: 2, Fps: 30, Loop: false, AreBeziersRestricted: false,
      CurveCount: 1, TotalSegmentCount: 1, TotalPointCount: 2,
      UserDataCount: 0, TotalUserDataSize: 0},
    Curves: [{Target: 'Parameter', Id: 'ParamAngleX', Segments: segments}],
  };
  if (options.bezier) document.Meta.TotalPointCount = 4;
  return document;
}
const clone = value => JSON.parse(JSON.stringify(value));
const close = (actual, expected, tolerance = 1e-10) => assert.ok(Math.abs(actual - expected) <= tolerance, `${actual} differs from ${expected}`);
const realIds = ['ParamAngleX', 'ParamMouthOpenY'];

test('linear samples hold before/after authored curve and use exact endpoints', () => {
  const curve = validateMotion(fixture(), {parameterIds: realIds}).curves[0];
  close(sampleCurve(curve, -1), 0); close(sampleCurve(curve, 0), 0);
  close(sampleCurve(curve, .5), .25); close(sampleCurve(curve, 1), .5);
  close(sampleCurve(curve, 2), 1); close(sampleCurve(curve, 3), 1);
});

test('unrestricted Bezier uses authored time handles rather than elapsed fraction', () => {
  const curve = validateMotion(fixture([0, 0, 1, 0, 0, 0, 1, 2, 1], {bezier: true})).curves[0];
  // x(u)=2u^3, y(u)=3u^2-2u^3, so at x=.25 the parameter u=.5.
  close(sampleCurve(curve, .25), .5); close(sampleCurve(curve, 0), 0); close(sampleCurve(curve, 2), 1);
  assert.ok(Math.abs(sampleCurve(curve, .25) - .04296875) > .4);
});

test('restricted Bezier uses elapsed fraction even with frame-rounded time handles', () => {
  const document = fixture([0, 0, 1, 2 / 3, 0, 4 / 3, 1, 2, 1], {bezier: true});
  document.Meta.AreBeziersRestricted = true;
  const curve = validateMotion(document).curves[0];
  close(sampleCurve(curve, .5), .15625); close(sampleCurve(curve, 1.5), .84375);
  document.Curves[0].Segments[3] = .2;
  close(sampleCurve(validateMotion(document).curves[0], .5), .15625);
  const rounded = fixture([0, 0, 1, .96, 0, 1.91, 1, 2.87, 1], {bezier: true});
  rounded.Meta.Duration = 2.9; rounded.Meta.AreBeziersRestricted = true;
  close(sampleCurve(validateMotion(rounded).curves[0], 2.87 / 4), .15625);
});

test('stepped holds start until endpoint; inverse stepped jumps at start', () => {
  const step = validateMotion(fixture([0, .2, 2, 2, .8])).curves[0];
  close(sampleCurve(step, 0), .2); close(sampleCurve(step, 1.999), .2); close(sampleCurve(step, 2), .8);
  const inverse = validateMotion(fixture([0, .2, 3, 2, .8])).curves[0];
  close(sampleCurve(inverse, -.01), .2); close(sampleCurve(inverse, 0), .8); close(sampleCurve(inverse, 1), .8);
});

test('shared segment endpoint uses the next inverse-stepped segment', () => {
  const document = fixture([0, 0, 0, 1, .5, 3, 2, 1]);
  document.Meta.TotalPointCount = 3; document.Meta.TotalSegmentCount = 2;
  const curve = validateMotion(document).curves[0];
  close(sampleCurve(curve, .999), .4995); close(sampleCurve(curve, 1), 1);
});

test('loop wraps exact duration and nonloop samples terminal pose', () => {
  const clip = validateMotion(fixture());
  close(sampleMotion(clip, 2).parameters[0].value, 1);
  const looped = sampleMotion(clip, 2, {loop: true});
  assert.equal(looped.loopCount, 1); assert.equal(looped.time, 0); close(looped.parameters[0].value, 0);
  close(sampleMotion(clip, 4.5, {loop: true}).parameters[0].value, .25);
});

test('global and per-parameter fade weights are sine eased', () => {
  const document = fixture(); document.FadeInTime = 1; document.FadeOutTime = .5;
  let clip = validateMotion(document);
  close(sampleMotion(clip, 0).parameters[0].weight, 0);
  close(sampleMotion(clip, .5).parameters[0].weight, .5);
  close(sampleMotion(clip, 1).parameters[0].weight, 1);
  close(sampleMotion(clip, 1.75).parameters[0].weight, .5);
  close(sampleMotion(clip, 2).parameters[0].weight, 0);
  close(sampleMotion(clip, 3, {loop: true}).parameters[0].weight, 1);
  document.Curves[0].FadeInTime = 0; document.Curves[0].FadeOutTime = 0;
  clip = validateMotion(document);
  close(sampleMotion(clip, 0).parameters[0].weight, 1);
  close(sampleMotion(clip, 2, {weight: .25}).parameters[0].weight, .25);
});

test('parsed clips detach and freeze source arrays', () => {
  const document = fixture(), clip = validateMotion(document);
  document.Curves[0].Segments[4] = 900;
  close(sampleCurve(clip.curves[0], 2), 1);
  assert.ok(Object.isFrozen(clip)); assert.ok(Object.isFrozen(clip.curves[0].segments[0].end));
});

test('rejects wrong metadata, counts, segment encoding, and nonfinite values', () => {
  const mutations = [
    document => { document.Version = 2; },
    document => { document.Meta.Duration = 0; },
    document => { document.Meta.Duration = Infinity; },
    document => { document.Meta.Fps = NaN; },
    document => { document.Meta.Loop = 1; },
    document => { document.Meta.AreBeziersRestricted = 'false'; },
    document => { document.Meta.TotalPointCount = 3; },
    document => { document.Meta.TotalSegmentCount = 0; },
    document => { document.Meta.CurveCount = 2; },
    document => { document.Curves[0].Segments[2] = 4; },
    document => { document.Curves[0].Segments[2] = .1; },
    document => { document.Curves[0].Segments[3] = 0; },
    document => { document.Curves[0].Segments[3] = 3; },
    document => { document.Curves[0].Segments[4] = NaN; },
    document => { document.Curves[0].Segments.pop(); },
    document => { document.FadeInTime = -2; },
  ];
  mutations.forEach(mutate => { const document = fixture(); mutate(document); assert.throws(() => validateMotion(document), TypeError); });
});

test('Bezier controls outside their segment time interval are rejected', () => {
  for (const segments of [[0, 0, 1, -.1, 0, 1, 1, 2, 1], [0, 0, 1, 0, 0, 3, 1, 2, 1]]) {
    assert.throws(() => validateMotion(fixture(segments, {bezier: true})), TypeError);
  }
});

test('crossed Bezier time handles inside the segment preserve authored values', () => {
  const curve = validateMotion(fixture([0, 0, 1, 1.5, 0, .5, 1, 2, 1], {bezier: true})).curves[0];
  close(sampleCurve(curve, .734375), .15625);
  // The extremal crossed handles have x\'(u)=0 at u=.5. Exact midpoint
  // sampling avoids a floating-point plateau shifting the value there.
  const stationary = validateMotion(fixture([0, 0, 1, 2, 0, 0, 1, 2, 1], {bezier: true})).curves[0];
  close(sampleCurve(stationary, 1), .5);
});

test('requires real model IDs for playback and rejects unsupported target types', () => {
  assert.throws(() => createPlayer(), /enumerate the real model parameters/);
  assert.throws(() => createPlayer({parameterIds: []}), /enumerate/);
  assert.throws(() => createPlayer({parameterIds: ['ParamAngleX', 'ParamAngleX']}), /Duplicate/);
  assert.throws(() => validateMotion(fixture(), {parameterIds: ['ParamMouthOpenY']}), /missing real model parameter/);
  for (const target of ['Model', 'PartOpacity', 'ParameterTypo']) {
    const document = fixture(); document.Curves[0].Target = target;
    assert.throws(() => validateMotion(document), /Unsupported motion target/);
  }
});

test('duplicate parameter curves are rejected rather than double-driving a value', () => {
  const document = fixture(); document.Curves.push(clone(document.Curves[0]));
  document.Meta.CurveCount = 2; document.Meta.TotalSegmentCount = 2; document.Meta.TotalPointCount = 4;
  assert.throws(() => validateMotion(document), /Duplicate curve/);
});

test('UserData checks order, duration, UTF-8 size and declared counts', () => {
  const document = fixture(); document.UserData = [{Time: .5, Value: 'Hi'}, {Time: 2, Value: '好'}];
  document.Meta.UserDataCount = 2; document.Meta.TotalUserDataSize = 5;
  const clip = validateMotion(document); assert.equal(clip.events.length, 2);
  for (const mutate of [
    value => { value.Meta.UserDataCount = 1; },
    value => { value.Meta.TotalUserDataSize = 3; },
    value => { value.UserData.reverse(); },
    value => { value.UserData[1].Time = 3; },
  ]) { const value = clone(document); mutate(value); assert.throws(() => validateMotion(value), TypeError); }
});

test('one-shot playback includes its endpoint and settles once', async () => {
  const player = createPlayer({parameterIds: realIds}), handle = player.play(fixture(), {id: 'test-linear'});
  close(player.update(1).tracks[0].parameters[0].value, .5);
  const terminal = player.update(1);
  close(terminal.tracks[0].parameters[0].value, 1);
  assert.deepEqual(await handle.finished, {id: 'test-linear', token: handle.token, reason: 'finished'});
  assert.equal(terminal.completions.length, 1); assert.equal(player.update(1).tracks.length, 0);
  assert.equal(player.update(1).completions.length, 0);
});

test('invalid replacement leaves active clip, clock, and promise intact', async () => {
  const player = createPlayer({parameterIds: realIds}), active = player.play(fixture(), {id: 'valid'});
  player.update(.5); const before = player.snapshot();
  const missing = fixture(); missing.Curves[0].Id = 'Missing';
  assert.throws(() => player.play(missing, {id: 'invalid'}), /missing real model parameter/);
  assert.throws(() => player.play(fixture(), {id: '', weight: 1}), /nonempty/);
  assert.throws(() => player.play(fixture(), {id: 'invalid', weight: 2}), /exceed one/);
  assert.deepEqual(player.snapshot(), before);
  player.update(1.5); assert.equal((await active.finished).reason, 'finished');
});

test('interruption crossfades outgoing clip and settles superseded token', async () => {
  const player = createPlayer({parameterIds: realIds}), oldDocument = fixture();
  oldDocument.FadeOutTime = .5;
  const old = player.play(oldDocument, {id: 'same-name'}); player.update(.5);
  const replacement = fixture([0, 1, 0, 2, 0]); replacement.FadeInTime = .5;
  const next = player.play(replacement, {id: 'same-name'});
  const halfway = player.update(.25);
  assert.equal(halfway.tracks.length, 2); assert.notEqual(old.token, next.token);
  close(halfway.tracks[0].parameters[0].weight, .5); close(halfway.tracks[1].parameters[0].weight, .5);
  const completed = player.update(.25);
  assert.equal((await old.finished).reason, 'interrupted');
  assert.equal(completed.completions[0].token, old.token);
  assert.deepEqual(player.snapshot().tracks.map(entry => entry.token), [next.token]);
  player.update(1.5); assert.equal((await next.finished).reason, 'finished');
});

test('pause and hidden contexts freeze active and outgoing clocks without event replay', () => {
  const document = fixture(); document.FadeOutTime = .5;
  document.UserData = [{Time: .5, Value: 'event'}]; document.Meta.UserDataCount = 1; document.Meta.TotalUserDataSize = 5;
  const player = createPlayer({parameterIds: realIds}); player.play(document, {id: 'event-motion'});
  player.update(.25); const before = player.snapshot();
  assert.equal(player.update(100, {paused: true}).events.length, 0); assert.deepEqual(player.snapshot(), before);
  assert.equal(player.update(100, {hidden: true}).events.length, 0); assert.deepEqual(player.snapshot(), before);
  const events = player.update(.25).events; assert.equal(events.length, 1);
  assert.equal(player.update(0).events.length, 0);
  player.play(fixture(), {id: 'next'}); const interrupted = player.snapshot();
  player.update(100, {paused: true}); assert.deepEqual(player.snapshot(), interrupted);
});

test('loop events cross boundaries exactly once including zero-time events', () => {
  const document = fixture(); document.Meta.Loop = true;
  document.UserData = [{Time: 0, Value: 'start'}, {Time: 1, Value: 'middle'}, {Time: 2, Value: 'end'}];
  document.Meta.UserDataCount = 3; document.Meta.TotalUserDataSize = 14;
  const player = createPlayer({parameterIds: realIds}); player.play(document, {id: 'loop'});
  assert.deepEqual(player.update(0).events.map(event => event.value), ['start']);
  assert.equal(player.update(0).events.length, 0);
  assert.deepEqual(player.update(2).events.map(event => [event.elapsed, event.value]), [[1, 'middle'], [2, 'start'], [2, 'end']]);
  assert.deepEqual(player.update(1).events.map(event => event.value), ['middle']);
});

test('cancelled outgoing clips stop emitting authored events', async () => {
  const document = fixture(); document.FadeOutTime = .5;
  document.UserData = [{Time: .3, Value: 'event'}]; document.Meta.UserDataCount = 1; document.Meta.TotalUserDataSize = 5;
  const player = createPlayer({parameterIds: realIds}), handle = player.play(document, {id: 'cancel'});
  player.update(.1); player.cancel();
  const halfway = player.update(.25); assert.equal(halfway.events.length, 0); close(halfway.tracks[0].parameters[0].weight, .5);
  player.update(.25); assert.equal((await handle.finished).reason, 'cancelled');
  assert.equal(player.update(1).tracks.length, 0);
});

test('immediate cancel finishes both active and already fading tracks once', async () => {
  const document = fixture(); document.FadeOutTime = 1;
  const player = createPlayer({parameterIds: realIds}), old = player.play(document, {id: 'old'});
  player.update(.2); const next = player.play(document, {id: 'next'}); player.update(.1);
  const frame = player.cancel({immediate: true});
  assert.equal(frame.tracks.length, 0); assert.equal(frame.completions.length, 2);
  assert.equal((await old.finished).reason, 'cancelled'); assert.equal((await next.finished).reason, 'cancelled');
  assert.equal(player.update(1).completions.length, 0);
});

test('reduced motion cancels every track without advancing or resuming later', async () => {
  const document = fixture(); document.FadeOutTime = .5;
  const player = createPlayer({parameterIds: realIds}), old = player.play(document, {id: 'old'});
  player.update(.2); const next = player.play(document, {id: 'next'});
  const frame = player.update(100, {reducedMotion: true});
  assert.equal(frame.tracks.length, 0); assert.equal(frame.events.length, 0); assert.equal(frame.completions.length, 2);
  assert.equal((await old.finished).reason, 'reduced_motion'); assert.equal((await next.finished).reason, 'reduced_motion');
  assert.equal(player.update(.5).tracks.length, 0);
});

test('destroy settles once and rejects future playback', async () => {
  const player = createPlayer({parameterIds: realIds}), handle = player.play(fixture(), {id: 'exit'});
  assert.equal(player.destroy().completions.length, 1);
  assert.equal((await handle.finished).reason, 'disposed');
  assert.equal(player.destroy().completions.length, 0);
  assert.throws(() => player.play(fixture(), {id: 'late'}), /disposed/);
  assert.equal(player.update(1).tracks.length, 0);
});

test('snapshots detach state and invalid updates do not partially advance it', () => {
  const player = createPlayer({parameterIds: realIds}); player.play(fixture(), {id: 'snapshot'});
  const snapshot = player.snapshot(); snapshot.tracks[0].elapsed = 999;
  assert.equal(player.snapshot().tracks[0].elapsed, 0);
  for (const dt of [-1, NaN, Infinity]) assert.throws(() => player.update(dt), TypeError);
  assert.equal(player.snapshot().tracks[0].elapsed, 0);
});

test('malformed update booleans cannot pause, advance, or cancel active playback', async () => {
  const player = createPlayer({parameterIds: realIds}), handle = player.play(fixture(), {id: 'flags'});
  player.update(.25); const before = player.snapshot();
  for (const context of [null, [], 'false', {paused: 'false'}, {hidden: 1}, {reducedMotion: 'false'}, {reducedMotion: null}]) {
    assert.throws(() => player.update(.5, context), TypeError);
    assert.deepEqual(player.snapshot(), before);
  }
  player.update(1.75, {paused: false, hidden: false, reducedMotion: false});
  assert.equal((await handle.finished).reason, 'finished');
});

test('malformed cancellation booleans leave both incoming and outgoing tracks intact', async () => {
  const document = fixture(); document.FadeOutTime = .5;
  const player = createPlayer({parameterIds: realIds}), old = player.play(document, {id: 'old'});
  player.update(.25); const next = player.play(document, {id: 'next'}); player.update(.1);
  const before = player.snapshot();
  for (const settings of [null, [], 'false', {immediate: 'false'}, {immediate: 0}, {immediate: null}]) {
    assert.throws(() => player.cancel(settings), TypeError);
    assert.deepEqual(player.snapshot(), before);
  }
  player.update(.4); assert.equal((await old.finished).reason, 'interrupted');
  player.update(1.5); assert.equal((await next.finished).reason, 'finished');
});

test('oversized loop event updates fail atomically', () => {
  const document = fixture(); document.Meta.Loop = true;
  document.UserData = [{Time: 0, Value: 'event'}]; document.Meta.UserDataCount = 1; document.Meta.TotalUserDataSize = 5;
  const player = createPlayer({parameterIds: realIds}); player.play(document, {id: 'events'});
  const before = player.snapshot(); assert.throws(() => player.update(25000), RangeError);
  assert.deepEqual(player.snapshot(), before);
});
