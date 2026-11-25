'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const approach=require('../../zoeos_ui/web/interface-approach');
const character=require('../../zoeos_ui/web/character-renderer');
const layout=require('../../zoeos_ui/web/presence-layout');
const bridge=require('../../zoeos_ui/web/zoe-v5-motion-bridge');
const room=require('../../zoeos_ui/web/room-motion');
const stage={left:0,top:0,width:1000,height:640},start={x:.5,depth:.1};
const view=layout.compute({stage,viewport:stage,position:start});
const project=position=>{
 const v=layout.compute({stage,viewport:stage,position,previousMode:'room'});
 if(v.mode!=='room')return null;
 const l=v.layout,p=character.project(position),h=l.bodyHeight*l.fit;
 return {x:l.ox+p.x*l.fit,y:l.oy+p.y*l.fit,width:h*.72,height:h*1.12};
};
const scene={target:{left:740,top:290,width:80,height:40},safe:view.safe,start,project,
 unproject:(x,y)=>character.unproject((x-view.layout.ox)/view.layout.fit,(y-view.layout.oy)/view.layout.fit),obstacles:[],gap:12};
test('native projection, non-mutating direct route preview and clear sweep',()=>{
 const p=approach.plan(scene);assert.equal(p.side,'right');
 const m=room.createMotion({position:start}),r=m.previewRoute(p.destination);
 assert.equal(r.status,'ready');assert.equal(r.path.length,2);assert.equal(m.snapshot().status,'idle');
 assert.equal(approach.travelClear({...scene,destination:p.destination}),true);
});
test('new obstruction invalidates remaining route',()=>{
 const p=approach.plan(scene);
 assert.equal(approach.travelClear({...scene,destination:p.destination,obstacles:[{left:560,top:100,width:20,height:500}]}),false);
});
test('target side controls arm while legacy pointing remains compatible',()=>{
 assert.equal(bridge.poseFromState({gesture:'point',pointSide:'right'}).sr,-26);
 assert.equal(bridge.poseFromState({gesture:'point',pointSide:'left'}).sl,26);
 assert.equal(bridge.poseFromState({gesture:'point'}).sr,-26);
});
