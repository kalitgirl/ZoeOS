const test=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const path=require('node:path');
const read=p=>fs.readFileSync(path.join(__dirname,'..',p),'utf8');
const d=require('../zoeos_ui/web/zoe-head-depth-candidate.js'),f=require('../zoeos_ui/assets/zoe-registered-face.js');
const api=new Function('ImageData','const module={exports:{}};\n'+read('zoeos_ui/web/zoe-face-depth-composition.js')+'\nreturn module.exports;')(class{constructor(data,w,h){this.data=data;this.width=w;this.height=h;}});
function checks(api,d,f,original){
 let count=0,variants=0,poses=0,minimumChanges=Infinity;
 const check=(v,m)=>{if(!v)throw Error(m);count++};
 const rects=[{x:14,y:70,w:49,h:32},{x:75,y:70,w:49,h:32},{x:45,y:113,w:47,h:27}];
 const alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
 function raw(s){const a=new Uint8Array(Math.floor(s.length*3/4));let j=0,b=0,v=0;for(const c of s){if(c==="=")break;const n=alphabet.indexOf(c);if(n<0)throw Error("bad base64");v=(v<<6)|n;b+=6;if(b>=8){b-=8;a[j++]=(v>>b)&255;}}return a.subarray(0,j);}
 function compose(state){const out=new Uint8ClampedArray(original);f.selected(...state).forEach((s,i)=>{const a=raw(s),r=rects[i];if(a.length!==r.w*r.h*4)throw Error("patch dimensions");for(let y=0;y<r.h;y++)out.set(a.subarray(y*r.w*4,(y+1)*r.w*4),((r.y+y)*136+r.x)*4);});return out;}
 function differences(a,b){const out=new Set();for(let i=0;i<a.length;i+=4)if([0,1,2,3].some(k=>a[i+k]!==b[i+k]))out.add(i/4);return out;}
 const equal=(a,b)=>a.length===b.length&&a.every((v,i)=>v===b[i]);
 const base=compose([0,0,0,0,0]);
 const states=[[0,0,1,0,0],[0,0,.5,0,0],[0,0,0,1,0],[0,0,0,.5,0],[0,0,0,0,.25],[0,0,0,0,.5],[0,0,0,0,.75],[0,0,0,0,1],[0,0,1,1,1]];
 for(const y of [-1,0,1])for(const x of [-1,0,1])if(x||y)states.push([x,y,0,0,0]);
 for(const yaw of [-12,0,12])for(const pitch of [-8,0,8]){
   poses++;
   const neutral=d.warp(base,yaw,pitch);
   const a=d.warp(compose(states[0]),yaw,pitch),b=d.warp(compose(states[2]),yaw,pitch),c=d.warp(compose(states[7]),yaw,pitch);
   const A=differences(a,neutral),B=differences(b,neutral),C=differences(c,neutral);
   check(A.size>0&&B.size>0&&C.size>0,"channels survive");
   check([...A].every(x=>!B.has(x)&&!C.has(x))&&[...B].every(x=>!C.has(x)),"independent patches");
   const joint=d.warp(compose(states[8]),yaw,pitch);
   check(equal(joint,neutral.map((x,i)=>A.has(i>>2)?a[i]:B.has(i>>2)?b[i]:C.has(i>>2)?c[i]:x)),"simultaneous composition exact");
   for(const state of states){
     const src=compose(state),out=d.warp(src,yaw,pitch),changes=differences(out,neutral).size;
     check(changes>0,"variant survives");
     check(equal(out.subarray(132*136*4),src.subarray(132*136*4)),"attachment unchanged by warp");
     if(!yaw&&!pitch)check(equal(src,out),"neutral warp exact");
     minimumChanges=Math.min(minimumChanges,changes);variants++;
   }
 }
 const src={width:136,height:147,getContext(){return {getImageData(){return {data:base}}}}};
 let written=null;const doc={createElement(){return {getContext(){return {putImageData(image){written=image.data}}}}}};
 const render=api.create(d,doc);
 check(render.render(src,0,0)===src&&written===null,"zero bypass");
 const target=render.render(src,12,8);
 check(target!==src&&equal(written,d.warp(base,12,8)),"compositor uses registered pixels");
 return {count,variants,poses,minimumChanges};
}
test('registered face texture independence through depth warp',()=>{const h=read('zoeos_ui/assets/zoe-v510-primary.html'),s=read('character/zoe-v510-facial-registration/register-mouth.cjs');const l=h.split('\n').find(x=>x.startsWith('const layers=')),layers=JSON.parse(l.slice(13,l.lastIndexOf(']')+1));const decode=new Function(s.slice(s.indexOf(' const chars='),s.indexOf(' function png('))+'\nreturn decode')();assert.equal(checks(api,d,f,decode(layers[1].data).pixels).count,352);});
