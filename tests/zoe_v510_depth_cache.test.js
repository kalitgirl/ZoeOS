const test=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const path=require('node:path');
const read=p=>fs.readFileSync(path.join(__dirname,'..',p),'utf8');const api=require('../zoeos_ui/web/zoe-head-depth-candidate.js'),f=require('../zoeos_ui/assets/zoe-registered-face.js');
// Frozen RC119 raster algorithm, with unchanged geometry functions.
const reference={warp:(function(){const {W,H,valid,mesh,cross}=api;const clamp=(v,a,b)=>Math.min(b,Math.max(a,v));
 function warp(pixels,yaw,pitch){
   if(!(pixels instanceof Uint8Array||pixels instanceof Uint8ClampedArray)||pixels.length!==W*H*4||!valid(yaw,pitch))throw Error('invalid_head_pixels');
   if(yaw===0&&pitch===0)return new Uint8ClampedArray(pixels);
   const m=mesh(yaw,pitch),out=new Uint8ClampedArray(pixels.length),covered=new Uint8Array(W*H);
   for(const indices of m.triangles){
     const [a,b,c]=indices.map(i=>m.vertices[i]),det=cross(a.dst,b.dst,c.dst);
     if(det<=0)throw Error('folded_head_triangle');
     const minX=Math.max(0,Math.ceil(Math.min(a.dst[0],b.dst[0],c.dst[0])-1e-8)),maxX=Math.min(W-1,Math.floor(Math.max(a.dst[0],b.dst[0],c.dst[0])+1e-8));
     const minY=Math.max(0,Math.ceil(Math.min(a.dst[1],b.dst[1],c.dst[1])-1e-8)),maxY=Math.min(H-1,Math.floor(Math.max(a.dst[1],b.dst[1],c.dst[1])+1e-8));
     for(let y=minY;y<=maxY;y++)for(let x=minX;x<=maxX;x++){
       const p=[x,y],u=cross(p,b.dst,c.dst)/det,v=cross(a.dst,p,c.dst)/det,w=1-u-v;
       if(Math.min(u,v,w)<-1e-8)continue;
       const index=y*W+x;if(covered[index])continue;covered[index]=1;
       const sx=clamp(Math.round(u*a.src[0]+v*b.src[0]+w*c.src[0]),0,W-1),sy=clamp(Math.round(u*a.src[1]+v*b.src[1]+w*c.src[1]),0,H-1);
       out.set(pixels.subarray((sy*W+sx)*4,(sy*W+sx)*4+4),index*4);
     }
   }
   if(covered.some(x=>!x))throw Error('uncovered_head_pixel');
   return out;
 }

return warp;})()};
function checks(api,reference,f,original){
 let assertions=0,frames=0,bytes=0;const check=(v,m)=>{if(!v)throw Error(m);assertions++};
 const rects=[{x:14,y:70,w:49,h:32},{x:75,y:70,w:49,h:32},{x:45,y:113,w:47,h:27}],alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
 function raw(s){const a=new Uint8Array(Math.floor(s.length*3/4));let j=0,b=0,v=0;for(const c of s){if(c==="=")break;const n=alphabet.indexOf(c);v=(v<<6)|n;b+=6;if(b>=8){b-=8;a[j++]=(v>>b)&255;}}return a.subarray(0,j);}
 function compose(state){const out=new Uint8ClampedArray(original);f.selected(...state).forEach((s,i)=>{const a=raw(s),r=rects[i];for(let y=0;y<r.h;y++)out.set(a.subarray(y*r.w*4,(y+1)*r.w*4),((r.y+y)*136+r.x)*4);});return out;}
 const inputs=[[0,0,0,0,0],[-1,1,1,0,.5],[1,-1,0,1,1],[0,0,1,1,.25],[1,1,.5,.5,.75]].map(compose);
 const eq=(a,b)=>a.length===b.length&&a.every((x,i)=>x===b[i]);
 api.clearCache();
 const poses=[[-12,-8],[-12,8],[-6,0],[0,-8],[0,0],[0,8],[6,0],[12,-8],[12,8],[3.14159,-2.71828],[-.00001,.00001]];
 for(const [yaw,pitch] of poses)for(const pixels of inputs){
   const a=api.warp(pixels,yaw,pitch),b=reference.warp(pixels,yaw,pitch);
   check(eq(a,b),"exact RGBA");check(eq(a.subarray(132*544),pixels.subarray(132*544)),"neck");
   frames++;bytes+=a.length;
 }
 let stats=api.cacheStats();check(stats.entries===8&&stats.misses===10&&stats.hits===40,"bounded LRU");
 api.clearCache();const a=api.warp(inputs[0],12,8);a.fill(0);
 const b=api.warp(inputs[1],12,8);check(eq(b,reference.warp(inputs[1],12,8)),"no stale facial pixels");check(api.cacheStats().hits===1,"same geometry");
 for(let i=0;i<100;i++)api.warp(inputs[0],i/10,1);
 check(api.cacheStats().entries===8&&api.cacheStats().bytes===8*136*147*4,"memory bounded");
 api.clearCache();check(api.cacheStats().entries===0&&api.cacheStats().hits===0,"reset");
 for(const args of [[inputs[0],NaN,0],[inputs[0],13,0],[new Uint8Array(4),0,0]]){let fail=false;try{api.warp(...args)}catch(_){fail=true}check(fail,"invalid");}
 return {assertions,frames,bytes,stats};
}
test('exact cached mapping against RC119 raster',()=>{const h=read('zoeos_ui/assets/zoe-v510-primary.html'),s=read('character/zoe-v510-facial-registration/register-mouth.cjs');const l=h.split('\n').find(x=>x.startsWith('const layers=')),layers=JSON.parse(l.slice(13,l.lastIndexOf(']')+1));const decode=new Function(s.slice(s.indexOf(' const chars='),s.indexOf(' function png('))+'\nreturn decode')();assert.equal(checks(api,reference,f,decode(layers[1].data).pixels).assertions,118);});
