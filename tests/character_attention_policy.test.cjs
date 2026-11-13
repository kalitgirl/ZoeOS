'use strict';
const {test}=require('node:test');const a=require('node:assert/strict');const p=require('../zoeos_ui/web/character-attention-policy.js');
test('destination leads pointer while moving',()=>a.equal(p.select({moving:true,destination:{x:2,y:0},pointer:{x:-1,y:0}}).x,1));
test('active interface target wins',()=>a.equal(p.select({attending:true,interfaceTarget:{x:0,y:1},moving:true,destination:{x:1,y:0}}).reason,'interface'));
test('curiosity shapes idle glance and reduced motion neutralizes',()=>{a.ok(p.select({seed:.25,hints:{gaze_curiosity:1}}).x>p.select({seed:.25,hints:{gaze_curiosity:0}}).x);a.equal(p.select({reducedMotion:true}).x,0);});
