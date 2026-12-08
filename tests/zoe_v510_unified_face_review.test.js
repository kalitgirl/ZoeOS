const test=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const path=require('node:path');
const read=p=>fs.readFileSync(path.join(__dirname,'..',p),'utf8'),api=require('../zoeos_ui/web/zoe-unified-face-review.js');
const mod=(src,ImageData)=>new Function("ImageData","const module={exports:{}};\n"+src+"\nreturn module.exports;")(ImageData);
function checks(api,mod,src,original){
 class ImageData{constructor(data,width,height){this.data=data;this.width=width;this.height=height;}}
 const viseme=mod(src.v,ImageData),expression=mod(src.e,ImageData),depthComposition=mod(src.c,ImageData),depth=mod(src.d,ImageData),faceModule=mod(src.f,ImageData);
 let n=0,frames=0,bytes=0;const check=(v,m)=>{if(!v)throw Error(m);n++},eq=(a,b)=>a.length===b.length&&a.every((x,i)=>x===b[i]);
 const rects=[{x:14,y:70,w:49,h:32},{x:75,y:70,w:49,h:32},{x:45,y:113,w:47,h:27}],alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
 function raw(s){const a=new Uint8Array(Math.floor(s.length*3/4));let j=0,b=0,v=0;for(const c of s){if(c==="=")break;const z=alphabet.indexOf(c);v=(v<<6)|z;b+=6;if(b>=8){b-=8;a[j++]=(v>>b)&255;}}return a.subarray(0,j);}
 function harness(){
   const counts={registered:0,reads:0,writes:0};
   function canvas(){let pixels=new Uint8ClampedArray(136*147*4);const ctx={getImageData(){counts.reads++;return {data:pixels.slice()};},putImageData(im){counts.writes++;pixels=im.data.slice();}};return {width:136,height:147,getContext:()=>ctx,peek:()=>pixels.slice(),set:p=>{pixels=p;}};}
   const doc={createElement:canvas},base=canvas();
   const registered={render(im,...state){counts.registered++;const out=new Uint8ClampedArray(original);faceModule.selected(...state).forEach((s,i)=>{const a=raw(s),r=rects[i];for(let y=0;y<r.h;y++)out.set(a.subarray(y*r.w*4,(y+1)*r.w*4),((r.y+y)*136+r.x)*4);});base.set(out);return base;}};
   return {doc,registered,counts};
 }
 const A=harness(),B=harness(),candidate=api.create({registered:B.registered,viseme,expression,depthComposition,depth,doc:B.doc});
 const timedRenderer=viseme.createTimedRenderer(A.doc),manualRenderer=viseme.create(A.doc),exprRenderer=expression.create(A.doc),depthRenderer=depthComposition.create(depth,A.doc);
 const im={complete:true,naturalWidth:136,naturalHeight:147,src:'original'};
 function legacy(im,face,manual,timed,expr,brows,axes,enabled){
   let image=A.registered.render(im,...face);
   if(timed!==null)image=timedRenderer.render(A.registered,im,face,timed);else if(manual!==null)image=manualRenderer.render(image,manual);
   if(expr.some(Boolean)||brows.some(Boolean))image=exprRenderer.render(image,expr,face[4],brows);
   if(enabled)image=depthRenderer.render(image,axes[1],axes[2]);return image;
 }
 const clip=viseme.validateClip({schema:'zoe-speech-visemes-v1',cues:[{start:0,end:.2,viseme:'A'},{start:.2,end:.28,viseme:'MBP'},{start:.28,end:.5,viseme:'O'}]});
 const scenarios=[];
 for(const eyes of [[0,0],[1,0],[0,1],[1,1]])for(const pose of [[0,0,0],[0,12,-8]]){
   for(const time of [.01,.1,.24,.29,.4]){const timed=viseme.sampleClip(clip,time),mood=expression.emotionalPreset('happy',.5);scenarios.push([[.5,-.5,...eyes,timed.opening],null,timed,mood.expression,mood.brows,pose,true]);}
   scenarios.push([[0,0,...eyes,.25],'FV',null,[0,0,0,0],[0,0],pose,false]);
   scenarios.push([[0,0,...eyes,0],null,null,[0,0,0,0],[0,0],pose,true]);
 }
 for(const args of scenarios)for(let repeat=0;repeat<2;repeat++){
   const expected=legacy(im,...args).peek(),got=candidate.render(im,...args).peek();
   check(eq(got,expected),"exact stage pixels");frames++;bytes+=got.length;
 }
 const measured={legacy:{...A.counts},candidate:{...B.counts},cache:candidate.stats()};
 check(measured.cache.hits>=scenarios.length&&measured.cache.entries===1,"one frame cache");
 check(measured.candidate.registered<measured.legacy.registered&&measured.candidate.reads<measured.legacy.reads&&measured.candidate.writes<measured.legacy.writes,"fewer operations");
 const last=scenarios.at(-1),before=candidate.stats().misses;
 candidate.render({...im},...last);check(candidate.stats().misses===before+1,"source identity invalidates");
 candidate.clear();check(candidate.stats().entries===0,"clear");
 let failed=false;try{candidate.render(im,[NaN,0,0,0,0],...last.slice(1))}catch(_){failed=true}check(failed&&candidate.stats().entries===0,"invalid state clears");
 return {assertions:n,frames,bytes,scenarios:scenarios.length,measured};
}
test('RC132 unified facial review matches staged pixels with fewer canvas operations',()=>{const h=read('zoeos_ui/assets/zoe-v510-primary.html'),s=read('character/zoe-v510-facial-registration/register-mouth.cjs');const l=h.split('\n').find(x=>x.startsWith('const layers=')),layers=JSON.parse(l.slice(13,l.lastIndexOf(']')+1));const decode=new Function(s.slice(s.indexOf(' const chars='),s.indexOf(' function png('))+'\nreturn decode')();const src={v:read('zoeos_ui/web/zoe-viseme-candidate.js'),e:read('zoeos_ui/web/zoe-expression-candidate.js'),c:read('zoeos_ui/web/zoe-face-depth-composition.js'),d:read('zoeos_ui/web/zoe-head-depth-candidate.js'),f:read('zoeos_ui/assets/zoe-registered-face.js')};assert.equal(checks(api,mod,src,decode(layers[1].data).pixels).assertions,117);});
