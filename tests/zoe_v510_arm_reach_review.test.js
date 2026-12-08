const test=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const path=require('node:path');const req=n=>require('../zoeos_ui/web/zoe-'+n+'-review.js');
function checks(api,carry,sk,author,occ,contact,sweep,grasp,source){
 let assertions=0,targets=0,frames=0,maxTargetError=0,maxBoneError=0,maxGripError=0;const check=(v,m)=>{if(!v)throw Error(m);assertions++},dist=(a,b)=>Math.hypot(...a.map((v,i)=>v-b[i]));
 const a=source.match(/const anchorDefaults=(\{[^\n]+\});/);check(!!a,'source anchors');const anchors=new Function('return ('+a[1]+')')();
 for(const side of ['L','R']){
   const g=api.geometry(side);check(JSON.stringify(g)===JSON.stringify(['shoulder','elbow','wrist'].map(k=>[anchors[k+side].x,anchors[k+side].y])),'calibrated geometry');
   for(const s of [-30,-20,-10,0,10,20,30])for(const e of [-30,-20,-10,0,10,20,30])for(const w of [-30,0,30]){
     const p={shoulder:s,elbow:e,wrist:w},f=api.forward(side,p),r=api.solve(side,{point:f.wrist,angle:f.angle},p);
     check(r.accepted,'reachable '+JSON.stringify(p));check(api.valid(r.pose),'joint limits');const v=api.forward(side,r.pose);
     const err=dist(v.wrist,f.wrist);maxTargetError=Math.max(maxTargetError,err);check(err<1e-7&&Math.abs(v.angle-f.angle)<1e-7,'target');
     for(const [x,y,u,v] of [[f.shoulder,f.elbow,g[0],g[1]],[f.elbow,f.wrist,g[1],g[2]]]){const z=Math.abs(dist(x,y)-dist(u,v));maxBoneError=Math.max(maxBoneError,z);check(z<1e-10,'bone length');}
     targets++;
   }
   check(!api.solve(side,{point:[9999,9999],angle:0}).accepted,'out of reach');
   check(!api.solve(side,{point:g[2],angle:90}).accepted,'orientation limit');
   for(const name of ['small','medium','large']){
     const c=carry.create(sk,author,occ,contact,sweep,grasp,side),o=grasp.fixture(name,side);check(c.attach(o).accepted,'attach');
     const frozen=JSON.stringify(c.snapshot().pose),from={shoulder:0,elbow:0,wrist:0},to={shoulder:side==='L'?25:-25,elbow:side==='L'?20:-20,wrist:side==='L'?-10:10};
     for(let i=0;i<=120;i++){
       const p=api.mix(from,to,i/120),r=api.move(c,side,p);check(r.accepted,'bounded move');check(JSON.stringify(r.state.pose)===frozen,'grip frozen');
       const err=dist(carry.inverse(r.state.worldObject.center,r.state.frame),o.center);maxGripError=Math.max(maxGripError,err);check(err<1e-12,'attachment');
       const f=api.forward(side,p),frame=r.state.frame,rest=g[2];check(dist([rest[0]+frame.position[0]*api.SCALE,rest[1]+frame.position[1]*api.SCALE],f.wrist)<1e-10,'wrist registration');frames++;
     }
     const before=c.snapshot();check(!api.move(c,side,{...to,wrist:99}).accepted&&JSON.stringify(c.snapshot())===JSON.stringify(before),'atomic rejection');
     check(!api.move(c,side==='L'?'R':'L',to).accepted,'side mismatch');
     check(c.beginRelease().accepted&&c.advanceRelease(1).accepted,'release at target');
     check(dist(c.snapshot().worldObject.center,before.worldObject.center)===0,'release stationary');
   }
 }
 const f={position:[1,-.2,.7],yaw:43,roll:-67},p=[.3,.8,-.4];check(dist(carry.inverse(carry.transform(p,f),f),p)<1e-12,'combined rotation inverse');
 check(!carry.validFrame({...f,roll:NaN}),'invalid roll');
 return {assertions,targets,frames,maxTargetError,maxBoneError,maxGripError};
}
test('RC154 calibrated reach and rigid carried grip',()=>assert.equal(checks(req('arm-reach'),req('object-carry'),req('five-digit'),req('digit-authoring'),req('digit-occlusion'),req('digit-contact'),req('digit-sweep'),req('object-grasp'),fs.readFileSync(path.join(__dirname,'../zoeos_ui/assets/zoe-v510-primary.html'),'utf8')).assertions,4413));
