'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const {REST,solve,targetFromScreen,apply}=require('../../zoeos_ui/web/pointing-ik');
function fk(side,s,e){
 const [h,k,w]=REST[side],r=Math.PI/180;
 const rot=(x,y,a)=>[x*Math.cos(a*r)-y*Math.sin(a*r),x*Math.sin(a*r)+y*Math.cos(a*r)];
 const u=rot(k[0]-h[0],k[1]-h[1],s),v=rot(w[0]-k[0],w[1]-k[1],s+e);
 return {x:h[0]+u[0]+v[0],y:h[1]+u[1]+v[1]};
}
test('both arm targets reconstruct from fixed rest lengths',()=>{
 for(const [side,s,e] of [['left',35,-20],['right',-35,20]]){
  const target=fk(side,s,e),p=solve(side,target);assert.ok(p);
  const actual=fk(side,p.shoulder,p.elbow);assert.ok(Math.hypot(actual.x-target.x,actual.y-target.y)<1e-7);
 }
});
test('unreachable target does not stretch bones',()=>assert.equal(solve('right',{x:1000,y:260}),null));
test('transport joint limits enforced',()=>assert.equal(solve('right',fk('right',-100,0)),null));
test('screen projection chooses facing edge and respects scale',()=>{
 const box={left:300,top:200,width:80,height:40},frame={left:100,top:20,scale:.5};
 assert.deepEqual(targetFromScreen(box,frame,'right'),{x:400,y:400});
 assert.deepEqual(targetFromScreen(box,frame,'left'),{x:560,y:400});
});
test('only chosen arm modified and input unchanged',()=>{
 const pose={sl:0,el:0,sr:0,er:0,kl:3},out=apply(pose,'right',fk('right',-35,20));
 assert.ok(out);assert.equal(out.sl,0);assert.equal(out.el,0);assert.equal(out.kl,3);assert.equal(pose.sr,0);assert.notEqual(out.sr,0);
});
test('invalid inputs and unreachable application fall back',()=>{
 assert.equal(solve('unknown',{x:1,y:2}),null);assert.equal(solve('left',{x:NaN,y:2}),null);
 assert.equal(apply({},'right',{x:1000,y:1000}),null);assert.equal(targetFromScreen({}, {}, 'left'),null);
});
