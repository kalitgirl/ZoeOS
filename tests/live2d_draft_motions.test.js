const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const {validateMotion, sampleCurve, sampleMotion, createPlayer} = require('../zoeos_ui/web/live2d-motion.js');

const uiRoot = path.join(__dirname, '..', 'zoeos_ui');
const readAsset = url => fs.readFileSync(path.join(uiRoot, url));
const jsonAsset = url => JSON.parse(readAsset(url));
const hash = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
const catalog = jsonAsset('/assets/live2d/zoe/draft-playback/motions.json');
const authoringBytes = readAsset(catalog.source_authoring.url);
const authoring = JSON.parse(authoringBytes);
const profile = new Map(authoring.parameters.map(parameter => [parameter.id, parameter]));
const activeIds = authoring.parameters.filter(parameter => parameter.preview_support === 'affine_draft').map(parameter => parameter.id);
const getMotion = id => {
  const entry = catalog.motions.find(motion => motion.id === id);
  const document = jsonAsset(entry.url);
  return {entry, document, clip: validateMotion(document, {parameterIds: activeIds})};
};
const close = (actual, expected, tolerance = 1e-9) => assert.ok(Math.abs(actual - expected) <= tolerance, `${actual} differs from ${expected}`);
const parameters = frame => Object.fromEntries(frame.parameters.map(parameter => [parameter.id, parameter.value]));
const limits = {ParamBreath: [0, .65], ParamAngleY: [-2, .5], ParamAngleZ: [-.15, .4],
  ParamZoeHairL: [-.18, .18], ParamZoeHairR: [-.16, .16], ParamZoeHairFront: [-.1, .1]};

test('catalog pins the actual authoring profile and identifies incomplete earlier-draft scope', () => {
  assert.equal(catalog.schema_version, 1);
  assert.equal(catalog.model_id, authoring.model_id);
  assert.equal(catalog.source_authoring.sha256, hash(authoringBytes));
  assert.equal(catalog.status, 'earlier_draft_motion_demos');
  assert.equal(catalog.artwork_ready, false);
  assert.equal(catalog.production_ready, false);
  assert.match(catalog.scope, /earlier-likeness/);
  assert.match(catalog.scope, /do not supply facial animation, broad postures, locomotion, wardrobe/);
  const model = jsonAsset(catalog.model_url);
  assert.equal(model.Version, 3);
  assert.equal(model.FileReferences.Moc, 'zoe-front-draft-candidate.moc3');
  assert.deepEqual(catalog.motions.map(motion => motion.id), ['idle-breathe', 'small-nod', 'hair-sway']);
});

test('all three delivered files match catalog hashes, timing and exact Motion3 metadata', () => {
  for (const entry of catalog.motions) {
    assert.equal(entry.sha256, hash(readAsset(entry.url)));
    const {document, clip} = getMotion(entry.id);
    assert.equal(document.Version, 3);
    assert.equal(document.Meta.Duration, entry.duration_seconds);
    assert.equal(document.Meta.Loop, entry.loop);
    assert.equal(document.FadeInTime, entry.fade_in_seconds);
    assert.equal(document.FadeOutTime, entry.fade_out_seconds);
    assert.equal(clip.fps, 30);
    assert.equal(clip.restricted, true);
    assert.deepEqual(clip.curves.map(curve => curve.id), entry.parameter_ids);
    assert.equal(document.Meta.CurveCount, clip.curves.length);
    assert.equal(document.Meta.TotalSegmentCount, clip.curves.reduce((count, curve) => count + curve.segments.length, 0));
    assert.equal(document.Meta.TotalPointCount, clip.curves.reduce((count, curve) => count + 1 + curve.segments.length * 3, 0));
    assert.deepEqual(document.UserData, []);
    assert.equal(document.Meta.UserDataCount, 0);
    assert.equal(document.Meta.TotalUserDataSize, 0);
    assert.ok(Number.isFinite(clip.fadeIn) && clip.fadeIn > 0);
    assert.ok(Number.isFinite(clip.fadeOut) && clip.fadeOut > 0);
  }
});

test('clips drive only real active chest, head and hair controls with actual keyform effects', () => {
  const used = new Set();
  for (const entry of catalog.motions) {
    for (const curve of getMotion(entry.id).clip.curves) {
      const parameter = profile.get(curve.id);
      assert.ok(parameter, `Missing source parameter ${curve.id}`);
      assert.equal(parameter.preview_support, 'affine_draft');
      assert.ok(parameter.keyforms.some(keyform => keyform.effects.length > 0));
      assert.ok(Object.hasOwn(limits, curve.id), `Unexpected control ${curve.id}`);
      assert.ok(!/Eye|Mouth|Arm|Elbow|Hand|Leg|Hip|Knee|Foot/.test(curve.id));
      used.add(curve.id);
    }
  }
  assert.deepEqual([...used].sort(), Object.keys(limits).sort());
  const excluded = authoring.parameters.filter(parameter => parameter.preview_support === 'requires_paint').map(parameter => parameter.id);
  assert.equal(excluded.length, 6);
  assert.ok(excluded.every(id => !used.has(id)));
});

test('dense sampling stays within both authored low amplitudes and genuine source parameter ranges', () => {
  for (const entry of catalog.motions) {
    const {clip} = getMotion(entry.id);
    for (let step = 0; step <= clip.duration * 300; step++) {
      const frame = sampleMotion(clip, step / 30);
      for (const parameter of frame.parameters) {
        const source = profile.get(parameter.id), [minimum, maximum] = limits[parameter.id];
        assert.ok(Number.isFinite(parameter.value));
        assert.ok(parameter.value >= minimum - 1e-10 && parameter.value <= maximum + 1e-10);
        assert.ok(parameter.value >= source.min && parameter.value <= source.max);
        assert.ok(Number.isFinite(parameter.weight) && parameter.weight >= 0 && parameter.weight <= 1);
      }
    }
  }
});

test('motion peaks produce measured chest breathing, a bounded head dip and staggered hair sway', () => {
  const breathe = getMotion('idle-breathe').clip;
  close(parameters(sampleMotion(breathe, 0)).ParamBreath, 0);
  close(parameters(sampleMotion(breathe, 2)).ParamBreath, .65);
  close(parameters(sampleMotion(breathe, 1)).ParamBreath, .325);
  const nod = getMotion('small-nod').clip;
  close(parameters(sampleMotion(nod, .6)).ParamAngleY, -2);
  close(parameters(sampleMotion(nod, .6)).ParamAngleZ, .4);
  close(parameters(sampleMotion(nod, 1.3)).ParamAngleY, .5);
  const hair = getMotion('hair-sway').clip;
  close(parameters(sampleMotion(hair, 1.5)).ParamZoeHairL, .18);
  close(parameters(sampleMotion(hair, 1.7)).ParamZoeHairR, .16);
  close(parameters(sampleMotion(hair, 1.2)).ParamZoeHairFront, -.1);
  close(parameters(sampleMotion(hair, 4.2)).ParamZoeHairFront, .1);
  assert.notEqual(parameters(sampleMotion(hair, 1.5)).ParamZoeHairL, parameters(sampleMotion(hair, 1.5)).ParamZoeHairR);
});

test('every curve starts and ends at source neutral and looping seams have zero endpoint slope', () => {
  const epsilon = 1e-5;
  for (const entry of catalog.motions) {
    const {clip} = getMotion(entry.id);
    for (const curve of clip.curves) {
      close(sampleCurve(curve, 0), profile.get(curve.id).default);
      close(sampleCurve(curve, clip.duration), profile.get(curve.id).default);
      if (clip.loop) {
        close(sampleCurve(curve, epsilon), sampleCurve(curve, 0), 1e-8);
        close(sampleCurve(curve, clip.duration - epsilon), sampleCurve(curve, clip.duration), 1e-8);
        assert.ok(Math.abs((sampleCurve(curve, epsilon) - sampleCurve(curve, 0)) / epsilon) < .0001);
        assert.ok(Math.abs((sampleCurve(curve, clip.duration) - sampleCurve(curve, clip.duration - epsilon)) / epsilon) < .0001);
      }
    }
    if (clip.loop) {
      for (let cycle = 1; cycle <= 4; cycle++) {
        const frame = sampleMotion(clip, cycle * clip.duration);
        assert.equal(frame.loopCount, cycle);
        assert.equal(frame.time, 0);
        for (const parameter of frame.parameters) close(parameter.value, profile.get(parameter.id).default);
      }
    }
  }
});

test('actual clip fade-in and one-shot fade-out blend smoothly and retain neutral endpoints', () => {
  for (const entry of catalog.motions) {
    const {clip} = getMotion(entry.id);
    for (const parameter of sampleMotion(clip, 0).parameters) close(parameter.weight, 0);
    for (const parameter of sampleMotion(clip, clip.fadeIn / 2).parameters) close(parameter.weight, .5);
    for (const parameter of sampleMotion(clip, clip.fadeIn).parameters) close(parameter.weight, 1);
    if (!clip.loop) {
      for (const parameter of sampleMotion(clip, clip.duration - clip.fadeOut / 2).parameters) close(parameter.weight, .5);
      for (const parameter of sampleMotion(clip, clip.duration).parameters) {
        close(parameter.weight, 0);
        close(parameter.value, profile.get(parameter.id).default);
      }
    } else {
      for (const parameter of sampleMotion(clip, clip.duration - clip.fadeOut / 2).parameters) close(parameter.weight, 1);
    }
  }
});

test('the actual head-dip clip completes once, emits neutral terminal values and leaves no active track', async () => {
  const {document, clip} = getMotion('small-nod');
  const player = createPlayer({parameterIds: activeIds});
  const handle = player.play(document, {id: 'small-nod'});
  const peak = player.update(.6);
  close(parameters(peak.tracks[0]).ParamAngleY, -2);
  const terminal = player.update(clip.duration - .6);
  assert.equal(terminal.tracks.length, 1);
  for (const parameter of terminal.tracks[0].parameters) close(parameter.value, profile.get(parameter.id).default);
  assert.deepEqual(await handle.finished, {id: 'small-nod', token: handle.token, reason: 'finished'});
  assert.equal(terminal.completions.length, 1);
  assert.equal(player.update(1).tracks.length, 0);
  assert.equal(player.update(1).completions.length, 0);
});

test('actual looping clips can stop with a finite fade and respect reduced motion cancellation', async () => {
  for (const id of ['idle-breathe', 'hair-sway']) {
    const {document, clip} = getMotion(id);
    const player = createPlayer({parameterIds: activeIds});
    const handle = player.play(document, {id});
    player.update(clip.fadeIn);
    player.cancel();
    const midway = player.update(clip.fadeOut / 2);
    for (const parameter of midway.tracks[0].parameters) close(parameter.weight, .5);
    player.update(clip.fadeOut / 2);
    assert.equal((await handle.finished).reason, 'cancelled');
    assert.equal(player.update(1).tracks.length, 0);
    const next = player.play(document, {id});
    const frame = player.update(1, {reducedMotion: true});
    assert.equal(frame.tracks.length, 0);
    assert.equal((await next.finished).reason, 'reduced_motion');
    assert.equal(player.update(1).tracks.length, 0);
    player.destroy();
  }
});
