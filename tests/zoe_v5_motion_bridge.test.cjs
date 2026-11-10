'use strict';
const {test} = require('node:test');
const assert = require('node:assert/strict');
const bridge = require('../zoeos_ui/web/zoe-v5-motion-bridge.js');

test('unready or missing state is never exposed to the preview', () => {
  assert.equal(bridge.selectState({ready: false}), null);
  assert.equal(bridge.selectState(null), null);
  const clean = bridge.selectState({ready: true, clock: 3, motion: {status: 'idle'}, gesture: 'idle'});
  assert.deepEqual(clean, {clock:3, moving:false, speed:0, gesture:'idle', armSwing:0});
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
  let draws = 0;
  const pose = Object.fromEntries(bridge.KEYS.map(k=>[k, 0]));
  const context = {
    window: {parent, addEventListener(k,fn) {handlers[k]=fn;}},
    vals:pose, draw() {draws++;}, limitAngle(_k, v) {return v;}, walkInitial:null,
    document:{getElementById() {return null;}},
  };
  vm.runInNewContext(source, context);
  const valid = {type:'zoe-v5-review-pose', version:1, pose:bridge.poseFromState({moving:true,clock:.4,speed:1})};
  handlers.message({source:{},data:valid}); assert.equal(draws,0);
  handlers.message({source:parent,data:{...valid,pose:{...valid.pose,hl:Infinity}}});assert.equal(draws,0);
  handlers.message({source:parent,data:valid});assert.equal(draws,1);
  assert.equal(pose.hl,valid.pose.hl);
});
