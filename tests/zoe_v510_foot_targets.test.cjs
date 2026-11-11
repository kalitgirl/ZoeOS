'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const foot=require('../zoeos_ui/web/zoe-v510-foot-targets.js');
const identity=p=>({x:p.x,y:p.depth});
const view={ox:20,oy:30,fit:2};
const frame={left:100,top:200,scale:.5};

test('world-space planted endpoint maps through room and scaled 700x1000 viewport',()=>{
 const result=foot.toCanvas({x:80,depth:130},view,frame,identity);
 assert.deepEqual(result,{x:160,y:180});
 const translated=foot.toCanvas({x:80,depth:130},{ox:120,oy:130,fit:2},
                             {left:200,top:300,scale:.5},identity);
 assert.deepEqual(translated,result,'camera and frame moving together leave foot coordinate stable');
});
test('both contact booleans and both world endpoints are required',()=>{
 const snapshot={pose:{
   left:{contact:true,world:{x:80,depth:130},privateTag:'never-export'},
   right:{contact:false,world:{x:90,depth:140}}},
   presence:{layout:view},secret:'not forwarded'};
 const t=foot.targets(snapshot,frame,identity);
 assert.deepEqual(t,{left:{contact:true,point:{x:160,y:180}},
                      right:{contact:false,point:{x:200,y:220}}});
 assert.equal(foot.validTargets(t),true);
 assert.equal(t.secret,undefined);
 assert.equal(t.left.privateTag,undefined);
 assert.equal(foot.targets({...snapshot,pose:{...snapshot.pose,left:{world:{x:80,depth:130}}}},frame,identity),null);
});
test('invalid camera, projection, invisible or extreme positions fail closed',()=>{
 assert.equal(foot.toCanvas({x:Infinity,depth:0},view,frame,identity),null);
 assert.equal(foot.toCanvas({x:30,depth:40},{...view,fit:0},frame,identity),null);
 assert.equal(foot.toCanvas({x:30,depth:40},view,{...frame,scale:0},identity),null);
 assert.equal(foot.toCanvas({x:30,depth:40},view,frame,()=>{throw Error('bad projection')}),null);
 assert.equal(foot.toCanvas({x:999999,depth:0},view,frame,identity),null);
 assert.equal(foot.validTargets({left:{contact:true,point:{x:NaN,y:0}},
                                right:{contact:false,point:{x:0,y:0}}}),false);
});
test('this is a standalone coordinate adapter, not a premature live feature switch',()=>{
 const fs=require('node:fs'),path=require('node:path');
 const primary=fs.readFileSync(path.join(__dirname,'../zoeos_ui/web/zoe-v510-primary.js'),'utf8');
 assert.ok(!primary.includes('ZoeV510FootTargets'),'separate branch must not silently activate coordinates');
 assert.equal(foot.WIDTH,700);assert.equal(foot.HEIGHT,1000);
});
