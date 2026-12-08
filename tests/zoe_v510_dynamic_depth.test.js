const test=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const path=require('node:path');
const read=p=>fs.readFileSync(path.join(__dirname,'..',p),'utf8');const api=require('../zoeos_ui/web/zoe-head-depth-candidate.js'),f=require('../zoeos_ui/assets/zoe-registered-face.js');
const base=(()=>{const {W,H,mesh,cross,valid}=api,clamp=(v,a,b)=>Math.min(b,Math.max(a,v));
 function buildMap(yaw,pitch){
   const m=mesh(yaw,pitch),map=new Int32Array(W*H).fill(-1);
   for(const indices of m.triangles){
     const [a,b,c]=indices.map(i=>m.vertices[i]),det=cross(a.dst,b.dst,c.dst);
     if(det<=0)throw Error('folded_head_triangle');
     const minX=Math.max(0,Math.ceil(Math.min(a.dst[0],b.dst[0],c.dst[0])-1e-8)),maxX=Math.min(W-1,Math.floor(Math.max(a.dst[0],b.dst[0],c.dst[0])+1e-8));
     const minY=Math.max(0,Math.ceil(Math.min(a.dst[1],b.dst[1],c.dst[1])-1e-8)),maxY=Math.min(H-1,Math.floor(Math.max(a.dst[1],b.dst[1],c.dst[1])+1e-8));
     for(let y=minY;y<=maxY;y++)for(let x=minX;x<=maxX;x++){
       const p=[x,y],u=cross(p,b.dst,c.dst)/det,v=cross(a.dst,p,c.dst)/det,w=1-u-v;
       if(Math.min(u,v,w)<-1e-8)continue;
       const index=y*W+x;if(map[index]!==-1)continue;
       const sx=clamp(Math.round(u*a.src[0]+v*b.src[0]+w*c.src[0]),0,W-1),sy=clamp(Math.round(u*a.src[1]+v*b.src[1]+w*c.src[1]),0,H-1);
       map[index]=sy*W+sx;
     }
   }
   if(map.some(x=>x<0))throw Error('uncovered_head_pixel');
   return map;
 }

 // RC128: bounded exact-key geometry cache; never cache facial pixels.
 const CACHE_LIMIT=8,maps=new Map();
 let hits=0,misses=0;
 function cachedMap(yaw,pitch){
   const key=yaw+':'+pitch;
   if(maps.has(key)){const m=maps.get(key);maps.delete(key);maps.set(key,m);hits++;return m;}
   const m=buildMap(yaw,pitch);misses++;
   maps.set(key,m);if(maps.size>CACHE_LIMIT)maps.delete(maps.keys().next().value);
   return m;
 }
 function clearCache(){maps.clear();hits=misses=0;}
 function cacheStats(){return {entries:maps.size,hits,misses,limit:CACHE_LIMIT,bytes:maps.size*W*H*4};}
 function warp(pixels,yaw,pitch){
   if(!(pixels instanceof Uint8Array||pixels instanceof Uint8ClampedArray)||pixels.length!==W*H*4||!valid(yaw,pitch))throw Error('invalid_head_pixels');
   if(yaw===0&&pitch===0)return new Uint8ClampedArray(pixels);
   const map=cachedMap(yaw,pitch),out=new Uint8ClampedArray(pixels.length);
   for(let i=0;i<map.length;i++){
     const src=map[i]*4,dst=i*4;
     out[dst]=pixels[src];out[dst+1]=pixels[src+1];out[dst+2]=pixels[src+2];out[dst+3]=pixels[src+3];
   }
   return out;
 }

return {warp,clearCache};})();
function checks(api,base,f,original){
 let n=0,frames=0,bytes=0;const check=(v,m)=>{if(!v)throw Error(m);n++},equal=(a,b)=>a.length===b.length&&a.every((x,i)=>x===b[i]);
 // Every source pixel has a unique 24-bit ID: tests map identity, not just colour equality.
 const ids=new Uint8ClampedArray(136*147*4);
 for(let i=0;i<136*147;i++){ids[4*i]=i&255;ids[4*i+1]=(i>>8)&255;ids[4*i+2]=173;ids[4*i+3]=255;}
 const rects=[{x:14,y:70,w:49,h:32},{x:75,y:70,w:49,h:32},{x:45,y:113,w:47,h:27}],alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
 function raw(s){const a=new Uint8Array(Math.floor(s.length*3/4));let j=0,b=0,v=0;for(const c of s){if(c==="=")break;const z=alphabet.indexOf(c);v=(v<<6)|z;b+=6;if(b>=8){b-=8;a[j++]=(v>>b)&255;}}return a.subarray(0,j);}
 function compose(state){const out=new Uint8ClampedArray(original);f.selected(...state).forEach((s,i)=>{const a=raw(s),r=rects[i];for(let y=0;y<r.h;y++)out.set(a.subarray(y*r.w*4,(y+1)*r.w*4),((r.y+y)*136+r.x)*4);});return out;}
 const faces=[[0,0,0,0,0],[-1,1,1,0,.5],[1,-1,0,1,1],[0,0,1,1,.25],[1,1,.5,.5,.75]].map(compose);
 const poses=[];for(const y of [-12,-6,0,6,12])for(const p of [-8,-4,0,4,8])poses.push([y,p]);
 for(let i=0;i<60;i++)poses.push([12*Math.sin(i*.137),8*Math.cos(i*.231)]);
 poses.push([1e-9,-1e-9],[-1e-9,1e-9]);
 api.clearCache();base.clearCache();
 for(let i=0;i<poses.length;i++){
   const [y,p]=poses[i],pixels=faces[i%faces.length];
   for(const input of [ids,pixels]){
     const a=api.warp(input,y,p),b=base.warp(input,y,p);
     check(equal(a,b),"exact raster at "+i);check(equal(a.subarray(132*544),input.subarray(132*544)),"neck");
     frames++;bytes+=a.length;
   }
 }
 const stats=api.cacheStats();check(stats.entries===8&&stats.hits===86&&stats.misses===86,"cache counts");
 return {assertions:n,poses:poses.length,frames,bytes,stats};
}
test('RC129 scalar raster exactly matches RC128 source maps',()=>{const h=read('zoeos_ui/assets/zoe-v510-primary.html'),s=read('character/zoe-v510-facial-registration/register-mouth.cjs');const l=h.split('\n').find(x=>x.startsWith('const layers=')),layers=JSON.parse(l.slice(13,l.lastIndexOf(']')+1));const decode=new Function(s.slice(s.indexOf(' const chars='),s.indexOf(' function png('))+'\nreturn decode')();assert.equal(checks(api,base,f,decode(layers[1].data).pixels).assertions,349);});
