'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const p=require('../zoeos_ui/web/facial-blink-policy.js');
test('blink closes and reopens smoothly',()=>{assert.equal(p.sample(0),0);assert.equal(p.sample(.085),1);assert.equal(p.sample(.22),0);assert.ok(p.sample(.15)>0&&p.sample(.15)<1);});
test('double blink and reduced motion',()=>{assert.ok(p.sample(.405,{double:true})>.99);assert.equal(p.sample(.405),0);assert.equal(p.sample(.085,{reducedMotion:true}),0);});
test('intervals are bounded and attention delays blinking',()=>{assert.equal(p.interval(-1),2.5);assert.equal(p.interval(9),5.5);assert.ok(p.interval(.5,{attending:true})>p.interval(.5));});
