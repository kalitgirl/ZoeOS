const test=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const path=require('node:path');const api=require('../zoeos_ui/web/zoe-hand-binding-review.js'),skeleton=require('../zoeos_ui/web/zoe-five-digit-review.js'),digit=require('../zoeos_ui/web/zoe-hand-digit-review.js');
function checks(api,skeleton,digit,source){
 let assertions=0,poses=0,triangles=0,rejected=0,minDet=Infinity,maxDet=0;const check=(v,m)=>{if(!v)throw Error(m);assertions++};
 for(const side of ['L','R']){
   const {layer,wrist}=api.sourceHand(source,side);check(!!digit.registration(layer,wrist),"source registration");
   for(let t=-3;t<=3;t+=.5)for(let f=-4;f<=4;f+=.5){
     const pose=api.smallPose(skeleton,side,t,f),p=api.project(skeleton,pose,side);
     check(p.supported&&p.angles[0]===t&&p.angles[1]===f,"exact projection");
     const m=digit.mesh(layer,wrist,...p.angles);check(!!m,"valid texture mesh");check(m.vertices.slice(0,m.xs.length).every(v=>v.dst.x===v.src.x&&v.dst.y===v.src.y),"fixed palm edge");poses++;triangles+=m.triangles.length;minDet=Math.min(minDet,m.minDet);maxDet=Math.max(maxDet,m.maxDet);
   }
   for(const name of ['point','grasp','pinch']){const p=api.project(skeleton,skeleton.preset(name),side);check(!p.supported&&p.angles===null,"unsupported preset");rejected++;}
   for(const n of skeleton.names){const p=skeleton.neutral();p[n].flex[0]=.1;check(!api.project(skeleton,p,side).supported,"unsupported flex");rejected++;}
   for(const n of skeleton.names.slice(1)){const p=skeleton.neutral();p[n].spread+=1;check(!api.project(skeleton,p,side).supported,"independent spread rejected");rejected++;}
   for(const [t,f] of [[3.1,0],[0,4.1]]){const p=skeleton.neutral();p.thumb.spread+=t;for(const n of skeleton.names.slice(1))p[n].spread+=f;check(!api.project(skeleton,p,side).supported,"unsafe rotation");rejected++;}
   const p=api.project(skeleton,skeleton.neutral(),side);check(p.supported&&p.angles.every(a=>a===0),"neutral");
 }
 check(!api.project(skeleton,null,'L').supported&&!api.project(skeleton,skeleton.neutral(),'X').supported,"invalid input");
 return {assertions,poses,triangles,rejected,minDet,maxDet};
}
test('RC146 strict skeletal-to-original two-region texture binding',()=>assert.equal(checks(api,skeleton,digit,fs.readFileSync(path.join(__dirname,'../zoeos_ui/assets/zoe-v510-primary.html'),'utf8')).assertions,1359));
