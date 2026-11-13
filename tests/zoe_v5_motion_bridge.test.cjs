'use strict';
const {test} = require('node:test');
const assert = require('node:assert/strict');
const bridge = require('../zoeos_ui/web/zoe-v5-motion-bridge.js');

test('unready or missing state is never exposed to the preview', () => {
  assert.equal(bridge.selectState({ready: false}), null);
  assert.equal(bridge.selectState(null), null);
  const clean = bridge.selectState({ready: true, clock: 3, motion: {status: 'idle'}, gesture: 'idle'});
  assert.deepEqual(clean, {clock:3, moving:false, speed:0, phase:0, feet:null, gesture:'idle', armSwing:0, gaze:{headYaw:0,headPitch:0,eyeX:0,eyeY:0}});
  assert.equal(clean.pendingDestination, undefined);
});

test('walking pose alternates support legs, and pauses neutralise movement', () => {
  const start = bridge.selectState({ready:true, motion:{status:'traveling', speed:1.4}, clock:0.24});
  const pose = bridge.poseFromState(start);
  assert.ok(pose.hl * pose.hr <= 0);
  assert.ok(pose.kl >= 0 && pose.kr >= 0);
  assert.ok(bridge.KEYS.every(k => Number.isFinite(pose[k]) && Math.abs(pose[k]) <= 65));
  const paused = bridge.selectState({ready:true, paused:true, motion:{status:'traveling',speed:1},clock:0.24});
  assert.ok(Object.values(bridge.poseFromState(paused)).every(n=>n===0));
});

test('gestures override arm controls and reject non-finite state', () => {
  const wave=bridge.poseFromState({moving:true,gesture:'wave',speed:Infinity,clock:NaN});
  assert.equal(wave.sr,-38); assert.equal(wave.er,-42);
  assert.ok(Object.values(wave).every(n=>Number.isFinite(n)));
});

test('publisher responds only to opt-in review requests without exposing unrelated state', () => {
  class FakeChannel {
    constructor(name) { this.name=name; FakeChannel.last=this; this.messages=[]; }
    postMessage(msg) { this.messages.push(msg); }
    close() { this.closed=true; }
  }
  let calls=0;
  const publisher=bridge.startPublisher({channelFactory:FakeChannel,getSnapshot:()=>{calls++;return {ready:true,clock:1,motion:{status:'idle'},privateMessage:'secret'};}});
  const channel=FakeChannel.last;
  channel.onmessage({data:{type:'other',version:1,requestId:'r'}});
  assert.equal(calls,0);
  channel.onmessage({data:{type:'request',version:1,requestId:'r'}});
  assert.equal(calls,1);
  assert.equal(channel.messages[0].type,'state');
  assert.equal(channel.messages[0].state.privateMessage,undefined);
  publisher.close(); assert.equal(channel.closed,true);
});

test('sandbox iframe receiver requires parent source, exact joint keys and finite angles', () => {
  const {readFileSync} = require('node:fs');
  const vm = require('node:vm');
  const python = readFileSync(require('node:path').join(__dirname, '../scripts/import_zoe_rig_v5.py'), 'utf8');
  const found = python.match(/BRIDGE_SCRIPT = r"""([\s\S]+?)"""\.encode\("utf-8"\)/);
  assert.ok(found, 'Version-pinned bridge script exists');
  const source = found[1].replace(/^<script>\s*/, '').replace(/\s*<\/script>$/, '');
  const parent = {};
  const handlers = {};
  let draws = 0, stops = 0;
  const pose = Object.fromEntries(bridge.KEYS.map(k=>[k, 0]));
  const context = {
    window: {parent, addEventListener(k,fn) {handlers[k]=fn;}},
    vals:pose, draw() {draws++;}, limitAngle(_k, v) {return v;}, walkInitial:{}, stopAlternatingWalk() {stops++;},
    document:{getElementById() {return null;}},
  };
  vm.runInNewContext(source, context);
  const valid = {type:'zoe-v5-review-pose', version:1, pose:bridge.poseFromState({moving:true,clock:.4,speed:1})};
  handlers.message({source:{},data:valid}); assert.equal(draws,0);
  handlers.message({source:parent,data:{...valid,pose:{...valid.pose,hl:Infinity}}});assert.equal(draws,0);
  handlers.message({source:parent,data:{...valid,pose:{...valid.pose,eyeX:0}}});assert.equal(draws,0);
  assert.equal(stops,0,'invalid poses cannot interrupt native playback');
  handlers.message({source:parent,data:valid});assert.equal(draws,1);assert.equal(stops,1);
  assert.equal(pose.hl,valid.pose.hl);
});


test('stance-aware legs use the real gait foot contact and phase, never a wall clock', () => {
  const pose = {phase:.25, armSwing:.24,
    left:{forward:-.22, knee:.07, lift:0, contact:true, world:{x:42,depth:50}},
    right:{forward:.17, knee:.66, lift:.10, contact:false, world:{x:100,depth:20}}};
  const state=bridge.selectState({ready:true,clock:21,pose,
    motion:{status:'traveling',speed:1.1},privateMessage:'secret'});
  assert.equal(state.feet.left.contact,true);
  assert.equal(state.feet.right.contact,false);
  assert.equal(state.feet.left.world,undefined);
  assert.equal(state.privateMessage,undefined);
  const angles=bridge.poseFromState(state);
  assert.ok(angles.kl<=7,'planted knee only has small stance bend');
  assert.ok(angles.kr>angles.kl,'lifting right knee is flexed');
  assert.ok(angles.hl>0 && angles.hr<0,'hip angles follow actual foot-relative offsets');
  const another=bridge.poseFromState({...state,clock:5210,speed:4.2});
  assert.deepEqual(another,angles,'wall-clock and claimed speed must not create independent steps');
  const stopped=bridge.selectState({ready:true,clock:21,pose,
    motion:{status:'idle',speed:0}});
  assert.equal(stopped.moving,false);
  assert.equal(bridge.poseFromState(stopped).kl,0);
  assert.equal(bridge.poseFromState(stopped).kr,0);
});

test('bad, missing or extreme foot data cannot publish private world coordinates or invalid joints', () => {
  const extreme = bridge.selectState({ready:true, motion:{status:'traveling'}, pose:{
    phase:Infinity,
    left:{forward:Infinity, knee:.3,lift:0,contact:true},
    right:{forward:-99,knee:99,lift:99,contact:false, world:{x:3,y:7}},
  }});
  assert.equal(extreme.feet,null,'if either side invalid, no partial contact frame is published');
  assert.ok(Object.values(bridge.poseFromState(extreme)).every(Number.isFinite));
  const bounded=bridge.selectState({ready:true,motion:{status:'traveling'},pose:{
    phase:.2,
    left:{forward:-99,knee:99,lift:99,contact:false},
    right:{forward:99,knee:99,lift:99,contact:true},
  }});
  const angles=bridge.poseFromState(bounded);
  assert.ok(bridge.KEYS.every(k=>Number.isFinite(angles[k])&&Math.abs(angles[k])<=65));
  assert.equal(angles.kl,51);
  assert.ok(angles.kr<=7);
});

test('signature character gestures use bounded existing v5 joints only while idle', () => {
  const gestures = ['hair_play', 'hat_straighten', 'pendant_touch', 'weight_shift', 'boot_tap'];
  for (const gesture of gestures) {
    const state = bridge.selectState({ready:true, gesture, motion:{status:'idle'}, pose:{}});
    assert.equal(state.gesture, gesture);
    const pose = bridge.poseFromState(state);
    assert.ok(bridge.KEYS.some(key => pose[key] !== 0), gesture);
    assert.deepEqual(Object.keys(pose).sort(), [...bridge.KEYS].sort());
    assert.ok(Object.values(pose).every(value => Number.isFinite(value) && Math.abs(value) <= 65));
    const walking = bridge.poseFromState({...state, moving:true, phase:0, feet:null});
    assert.equal(walking.sr, 0, 'idle arm signature must not interrupt locomotion');
  }
});

test('gaze is bounded independently and cannot mutate the eight-joint pose', () => {
  const state=bridge.selectState({ready:true, motion:{status:'idle'}, gaze:{
    headYaw:100, headPitch:-100, eyeX:Infinity, eyeY:.3, secret:'private'
  }});
  assert.deepEqual(state.gaze,{headYaw:.36,headPitch:-.18,eyeX:0,eyeY:.3});
  assert.equal(state.gaze.secret,undefined);
  assert.deepEqual(bridge.poseFromState(state),bridge.poseFromState({...state,gaze:null}));
});
