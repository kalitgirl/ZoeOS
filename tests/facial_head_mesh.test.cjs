'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const m=require('../zoeos_ui/web/facial-head-mesh.js');
test('neutral mesh preserves original artwork coordinates',()=>{const g=m.grid();assert.equal(g.points.length,81);assert.equal(g.triangles.length,128);for(const p of g.points)assert.deepEqual(p.source,p.target);});
test('jaw pivot remains fixed and angles are bounded',()=>{assert.deepEqual(m.project({x:68,y:139,z:0},99,-99),{x:68,y:139});assert.deepEqual(m.grid(99,-99),m.grid(.36,-.18));});
test('turn changes facial perspective without invalid vertices',()=>{const g=m.grid(.3,.1);assert.ok(g.points.some(p=>Math.abs(p.target.x-p.source.x)>1));assert.ok(g.points.every(p=>Number.isFinite(p.target.x)&&Number.isFinite(p.target.y)));});
