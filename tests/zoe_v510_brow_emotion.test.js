const test=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const path=require('node:path');
const read=p=>fs.readFileSync(path.join(__dirname,'..',p),'utf8');const api=require('../zoeos_ui/web/zoe-expression-candidate.js'),d=require('../zoeos_ui/web/zoe-head-depth-candidate.js'),f=require('../zoeos_ui/assets/zoe-registered-face.js');
function checks(api,f,d,original){
 let n=0,configs=0,minChanged=Infinity;const check=(v,m)=>{if(!v)throw Error(m);n++};
 const rects=[{x:14,y:70,w:49,h:32},{x:75,y:70,w:49,h:32},{x:45,y:113,w:47,h:27}],alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
 function raw(s){const a=new Uint8Array(Math.floor(s.length*3/4));let j=0,b=0,v=0;for(const c of s){if(c==="=")break;const n=alphabet.indexOf(c);v=(v<<6)|n;b+=6;if(b>=8){b-=8;a[j++]=(v>>b)&255;}}return a.subarray(0,j);}
 function compose(state){const out=new Uint8ClampedArray(original);f.selected(...state).forEach((s,i)=>{const a=raw(s),r=rects[i];for(let y=0;y<r.h;y++)out.set(a.subarray(y*r.w*4,(y+1)*r.w*4),((r.y+y)*136+r.x)*4);});return out;}
 const equal=(a,b)=>a.every((x,i)=>x===b[i]);
 for(const eyes of [[0,0],[1,0],[0,1],[1,1]])for(const mouth of [0,.5,1]){
   const src=compose([0,0,...eyes,mouth]);check(equal(src,api.warpBrows(src,[0,0])),"neutral");
   for(const side of [0,1])for(const sign of [-1,1]){
     const v=[0,0];v[side]=sign;const out=api.warpBrows(src,v);let changed=0,ok=true,alpha=true;
     for(let i=0;i<src.length;i+=4){const x=(i/4)%136,y=Math.floor(i/544);if(src[i+3]!==out[i+3])alpha=false;if([0,1,2].some(k=>src[i+k]!==out[i+k])){changed++;if(y<54||y>=70||(side===0?x>=68:x<68))ok=false;}}
     check(changed>0,"brow changed");check(ok,"side and brow rows");check(alpha,"alpha fixed");minChanged=Math.min(minChanged,changed);configs++;
   }
   for(const name of ["neutral","happy","curious","concerned","focused"]){
     const v=api.emotionalPreset(name,.8),out=api.warpBrows(api.warp(src,v.expression,mouth),v.brows);
     check(equal(out.subarray(70*544,103*544),src.subarray(70*544,103*544)),"registered eye/lash rows exact");
     check(equal(out.subarray(132*544),src.subarray(132*544)),"neck exact");
     const turned=d.warp(out,12,-8);check(equal(turned.subarray(132*544),src.subarray(132*544)),"depth neck");
   }
 }
 let t=0;const m=api.createMood(()=>t);
 check(m.step("happy",1).brows.every(x=>x===0),"initial");
 t=80;let state=m.step("happy",1);check(state.brows[0]>0&&state.brows[0]<.35,"smooth");
 t=160;state=m.step("curious",1);check(state.brows[0]>state.brows[1],"asymmetric");
 t=240;check(m.step("happy",1,false).brows.every(x=>x===0),"disabled");
 t=320;m.step("happy",1);t=400;m.step("happy",1);t=1000;check(m.step("happy",1).brows.every(x=>x===0),"gap reset");
 check(!api.validBrows(Array(2))&&!api.validBrows([0,2]),"strict");
 return {n,configs,minChanged};
}
test('brow motion and emotional presets preserve registered eyes and neck',()=>{const h=read('zoeos_ui/assets/zoe-v510-primary.html'),s=read('character/zoe-v510-facial-registration/register-mouth.cjs');const l=h.split('\n').find(x=>x.startsWith('const layers=')),layers=JSON.parse(l.slice(13,l.lastIndexOf(']')+1));const decode=new Function(s.slice(s.indexOf(' const chars='),s.indexOf(' function png('))+'\nreturn decode')();assert.equal(checks(api,f,d,decode(layers[1].data).pixels).n,342);});
