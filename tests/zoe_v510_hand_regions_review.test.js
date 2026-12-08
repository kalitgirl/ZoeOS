const test=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const path=require('node:path');const read=p=>fs.readFileSync(path.join(__dirname,'..',p),'utf8');const api=require('../zoeos_ui/web/zoe-hand-regions-review.js'),binding=require('../zoeos_ui/web/zoe-hand-binding-review.js');
function checks(api,binding,source,decode){
 let assertions=0;const check=(v,m)=>{if(!v)throw Error(m);assertions++},results=[];
 for(const side of ['L','R']){
   const {layer}=binding.sourceHand(source,side),im=decode(layer.data),r=api.partition(layer,im.pixels,side),out=api.reconstruct(r),parts=[r.palm,r.thumb,r.fingerGroup],counts=[0,0,0];
   check(out.length===im.pixels.length&&out.every((v,i)=>v===im.pixels[i]),"exact RGBA reconstruction");
   for(let i=0;i<r.labels.length;i++){
     const k=r.labels[i];check(k>=0&&k<=2,"unique ownership");
     check(parts.every((p,j)=>j===k||p.subarray(i*4,i*4+4).every(x=>x===0)),"no duplicate pixels");
     if(im.pixels[i*4+3]>=128)counts[k]++;
   }
   check(counts[1]===r.opaqueThumb&&counts[2]===r.opaqueFingerGroup,"opaque component identity");
   check(r.labels.slice(0,r.cut*r.w).every(x=>x===0),"proximal region fixed");
   const again=api.partition(layer,im.pixels,side);check(again.labels.every((v,i)=>v===r.labels[i]),"determinism");
   results.push({side,bytes:out.length,opaquePalm:counts[0],opaqueThumb:counts[1],opaqueFingerGroup:counts[2],fullPixels:r.labels.length});
 }
 const manifest={schema:'zoe-hand-digits-v1',side:'L',units:'source-pixels',width:100,height:100,layers:api.names.map((name,i)=>({name,path:'hands/'+name+'.png',sha256:String(i+1).repeat(64),order:i,parent:name==='palm'?null:'palm',joints:name==='palm'?[[50,10]]:[[20+i*10,35],[20+i*10,50],[20+i*10,65],[20+i*10,80]]}))};
 const good=api.validateManifest(manifest);check(good.valid&&!good.activationAllowed,"structural review only");
 const bad=[];
 const clone=()=>JSON.parse(JSON.stringify(manifest));
 let m=clone();m.layers.pop();bad.push(m);
 m=clone();m.layers[1].path=m.layers[2].path;bad.push(m);
 m=clone();m.layers[1].sha256=m.layers[2].sha256;bad.push(m);
 m=clone();m.layers[1].joints[1]=m.layers[1].joints[0];bad.push(m);
 m=clone();m.layers[1].order=m.layers[2].order;bad.push(m);
 m=clone();m.layers[1].parent='index';bad.push(m);
 m=clone();m.layers[1].joints[0]=[-1,10];bad.push(m);
 m=clone();m.layers[1].path='hands/../thumb.png';bad.push(m);
 m=clone();m.layers[1].name='fingerGroup';bad.push(m);
 m=clone();m.layers[1].name='palm';bad.push(m);
 m=clone();m.layers[1].sha256='unverified';bad.push(m);
 for(const v of bad){const a=api.validateManifest(v);check(!a.valid&&!a.activationAllowed,"malformed manifest rejected");}
 return {assertions,results,invalidManifests:bad.length};
}
test('RC147 lossless region extraction and future independent asset gate',()=>{const s=read('character/zoe-v510-facial-registration/register-mouth.cjs'),decode=new Function(s.slice(s.indexOf(' const chars='),s.indexOf(' function png('))+'\nreturn decode')();assert.equal(checks(api,binding,read('zoeos_ui/assets/zoe-v510-primary.html'),decode).assertions,14472);});
