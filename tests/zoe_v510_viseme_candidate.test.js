const test=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const path=require('node:path');
const read=p=>fs.readFileSync(path.join(__dirname,'..',p),'utf8');const api=require('../zoeos_ui/web/zoe-viseme-candidate.js'),f=require('../zoeos_ui/assets/zoe-registered-face.js'),e=require('../zoeos_ui/web/zoe-expression-candidate.js'),d=require('../zoeos_ui/web/zoe-head-depth-candidate.js');
function checks(api,f,e,d,original){
 let n=0,configs=0,changedShapes=0;const check=(v,m)=>{if(!v)throw Error(m);n++};
 const rects=[{x:14,y:70,w:49,h:32},{x:75,y:70,w:49,h:32},{x:45,y:113,w:47,h:27}],alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
 function raw(s){const a=new Uint8Array(Math.floor(s.length*3/4));let j=0,b=0,v=0;for(const c of s){if(c==="=")break;const z=alphabet.indexOf(c);v=(v<<6)|z;b+=6;if(b>=8){b-=8;a[j++]=(v>>b)&255;}}return a.subarray(0,j);}
 function compose(state){const out=new Uint8ClampedArray(original);f.selected(...state).forEach((s,i)=>{const a=raw(s),r=rects[i];for(let y=0;y<r.h;y++)out.set(a.subarray(y*r.w*4,(y+1)*r.w*4),((r.y+y)*136+r.x)*4);});return out;}
 const equal=(a,b)=>a.length===b.length&&a.every((x,i)=>x===b[i]);
 check(api.names.length===16,"native viseme count");
 for(const [ph,v] of [["M","MBP"],["B","MBP"],["P","MBP"],["AA1","A"],["UW","U"],["SH","CH"],["SIL","REST"]])check(api.fromPhoneme(ph)===v,"phoneme mapping");
 for(const name of api.names){
   const s=api.state(name);check(s.opening>=0&&s.opening<=1,"aperture range");
   for(const eyes of [[0,0],[1,0],[0,1],[1,1]]){
     const src=compose([.5,-.5,...eyes,s.opening]),out=api.warp(src,name);
     let changed=0,local=true,alpha=true;
     for(let i=0;i<src.length;i+=4){const x=i/4%136,y=Math.floor(i/544);if(src[i+3]!==out[i+3])alpha=false;if([0,1,2].some(k=>src[i+k]!==out[i+k])){changed++;if(y<115||y>=131||x<46||x>=91)local=false;}}
     check(local&&alpha,"local alpha preserving");
     check(equal(src.subarray(0,103*544),out.subarray(0,103*544)),"eyes exact");
     check(equal(src.subarray(132*544),out.subarray(132*544)),"neck exact");
     if(s.closed){check(s.opening===0&&changed===0,"exact closure");}else{check(changed>0,"shape changes");changedShapes++;}
     const mood=e.emotionalPreset("happy",.6),joint=e.warpBrows(e.warp(out,mood.expression,s.opening),mood.brows);
     if(s.closed)check(equal(joint.subarray(114*544+61*4,114*544+76*4),out.subarray(114*544+61*4,114*544+76*4)),"protected central aperture");
     const turned=d.warp(joint,12,-8);check(equal(turned.subarray(132*544),src.subarray(132*544)),"depth attachment");configs++;
   }
 }
 for(const x of ["INVALID",null,{}]){let bad=false;try{api.fromPhoneme(x)}catch(_){bad=true}check(bad,"invalid phoneme");}
 return {n,configs,changedShapes};
}
test('registered viseme candidate preserves closure, eye textures and neck',()=>{const h=read('zoeos_ui/assets/zoe-v510-primary.html'),s=read('character/zoe-v510-facial-registration/register-mouth.cjs');const l=h.split('\n').find(x=>x.startsWith('const layers=')),layers=JSON.parse(l.slice(13,l.lastIndexOf(']')+1));const decode=new Function(s.slice(s.indexOf(' const chars='),s.indexOf(' function png('))+'\nreturn decode')();assert.equal(checks(api,f,e,d,decode(layers[1].data).pixels).n,355);});
