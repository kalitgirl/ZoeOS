const test=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const path=require('node:path');
const api=require('../zoeos_ui/web/zoe-head-depth-candidate.js');
function checks(api,pixels){
 let assertions=0,minimumArea=Infinity,maximumDisplacement=0,changed=0;
 const check=(v,label)=>{if(!v)throw Error(label);assertions++};
 const neutral=api.warp(pixels,0,0);check(neutral.every((x,i)=>x===pixels[i]),"neutral exact");
 for(const yaw of [-12,-6,0,6,12])for(const pitch of [-8,-4,0,4,8]){
   const m=api.mesh(yaw,pitch);
   for(const t of m.triangles){
     const v=t.map(i=>m.vertices[i]),ratio=api.cross(...v.map(x=>x.dst))/api.cross(...v.map(x=>x.src));
     check(Number.isFinite(ratio)&&ratio>.45,"triangle area");minimumArea=Math.min(minimumArea,ratio);
   }
   for(const v of m.vertices){
     const d=Math.hypot(v.dst[0]-v.src[0],v.dst[1]-v.src[1]);maximumDisplacement=Math.max(maximumDisplacement,d);
     if(v.src[1]>=132||v.src[0]===0||v.src[0]===135||v.src[1]===0)check(d===0,"boundary fixed");
   }
   const result=api.warp(pixels,yaw,pitch);
   check(result.length===pixels.length,"full output");
   check(result.subarray(132*136*4).every((x,i)=>x===pixels[132*136*4+i]),"neck pixels exact");
   if(yaw||pitch){check(result.some((x,i)=>x!==pixels[i]),"actual deformation");changed++;}
 }
 for(const [yaw,pitch] of [[13,0],[0,9],[NaN,0]]){let ok=false;try{api.mesh(yaw,pitch)}catch(_){ok=true}check(ok,"invalid rejected");}
 return {assertions,minimumArea,maximumDisplacement,changed,configurations:25,vertices:api.mesh(0,0).vertices.length,triangles:api.mesh(0,0).triangles.length};
}
test('original head depth proxy: fixed attachment, no folds and complete raster',()=>{const read=p=>fs.readFileSync(path.join(__dirname,'..',p),'utf8');const h=read('zoeos_ui/assets/zoe-v510-primary.html'),s=read('character/zoe-v510-facial-registration/register-mouth.cjs');const l=h.split('\n').find(x=>x.startsWith('const layers=')),layers=JSON.parse(l.slice(13,l.lastIndexOf(']')+1));const decode=new Function(s.slice(s.indexOf(' const chars='),s.indexOf(' function png('))+'\nreturn decode')();const r=checks(api,decode(layers[1].data).pixels);assert.equal(r.assertions,9678);});
