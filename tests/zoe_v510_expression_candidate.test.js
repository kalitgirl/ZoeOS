const test=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const path=require('node:path');
const read=p=>fs.readFileSync(path.join(__dirname,'..',p),'utf8');const api=require('../zoeos_ui/web/zoe-expression-candidate.js'),d=require('../zoeos_ui/web/zoe-head-depth-candidate.js'),f=require('../zoeos_ui/assets/zoe-registered-face.js');
function checks(api,d,f,original){
 let count=0,configs=0,minChanged=Infinity;const check=(v,m)=>{if(!v)throw Error(m);count++};
 const rects=[{x:14,y:70,w:49,h:32},{x:75,y:70,w:49,h:32},{x:45,y:113,w:47,h:27}],alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
 function raw(s){const a=new Uint8Array(Math.floor(s.length*3/4));let j=0,b=0,v=0;for(const c of s){if(c==="=")break;const n=alphabet.indexOf(c);if(n<0)throw Error("base64");v=(v<<6)|n;b+=6;if(b>=8){b-=8;a[j++]=(v>>b)&255;}}return a.subarray(0,j);}
 function compose(state){const out=new Uint8ClampedArray(original);f.selected(...state).forEach((s,i)=>{const a=raw(s),r=rects[i];for(let y=0;y<r.h;y++)out.set(a.subarray(y*r.w*4,(y+1)*r.w*4),((r.y+y)*136+r.x)*4);});return out;}
 const equal=(a,b)=>a.every((v,i)=>v===b[i]);
 check(!api.valid(Array(4))&&!api.valid([0,0,0,2]),"strict state");
 for(const eyes of [[0,0],[1,0],[0,1],[1,1]])for(const mouth of [0,.5,1]){
   const src=compose([.5,-.5,...eyes,mouth]),neutral=api.warp(src,[0,0,0,0],mouth);
   check(equal(src,neutral),"neutral exact");
   for(let channel=0;channel<4;channel++)for(const sign of [-1,1]){
     const v=[0,0,0,0];v[channel]=sign;const out=api.warp(src,v,mouth);let changed=0,correct=true,alpha=true;
     for(let i=0;i<src.length;i+=4){const x=(i/4)%136,y=Math.floor(i/544);if(src[i+3]!==out[i+3])alpha=false;if([0,1,2].some(k=>src[i+k]!==out[i+k])){changed++;if((channel%2===0?x>=68:x<68)||y<103||y>=132||(channel<2?y>=114:y<=114)||x>=61&&x<=75&&channel>=2)correct=false;}}
     check(changed>0,"channel visible");check(correct,"local side and bounds");check(alpha,"alpha exact");minChanged=Math.min(minChanged,changed);configs++;
   }
   const joint=api.warp(src,[1,-1,1,-1],mouth);
   check(equal(joint.subarray(0,103*136*4),src.subarray(0,103*136*4)),"eye pixels exact");
   check(equal(joint.subarray(132*136*4),src.subarray(132*136*4)),"neck rows exact");
   const turned=d.warp(joint,12,-8);check(equal(turned.subarray(132*136*4),src.subarray(132*136*4)),"combined depth neck");
 }
 return {count,configs,minChanged};
}
test('asymmetric expressions protect registered eyes, central mouth and attachment',()=>{const h=read('zoeos_ui/assets/zoe-v510-primary.html'),s=read('character/zoe-v510-facial-registration/register-mouth.cjs');const l=h.split('\n').find(x=>x.startsWith('const layers=')),layers=JSON.parse(l.slice(13,l.lastIndexOf(']')+1));const decode=new Function(s.slice(s.indexOf(' const chars='),s.indexOf(' function png('))+'\nreturn decode')();assert.equal(checks(api,d,f,decode(layers[1].data).pixels).count,337);});
