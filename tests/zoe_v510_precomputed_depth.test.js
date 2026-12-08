const test=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const path=require('node:path');
const read=p=>fs.readFileSync(path.join(__dirname,'..',p),'utf8');const api=require('../zoeos_ui/web/zoe-head-depth-candidate.js'),f=require('../zoeos_ui/assets/zoe-registered-face.js');
const base=(()=>{
 const W=136,H=147,PX=68,PY=142,F=420,STRENGTH=.4;
 const clamp=(v,a,b)=>Math.min(b,Math.max(a,v));
 const smooth=v=>{v=clamp(v,0,1);return v*v*(3-2*v);};
 function valid(yaw,pitch){return Number.isFinite(yaw)&&Number.isFinite(pitch)&&Math.abs(yaw)<=12&&Math.abs(pitch)<=8;}
 // Authored relief proxy, not measured anatomy. No hidden-side synthesis.
 function depth(x,y){
   const q=((x-68)/65)**2+((y-75)/76)**2;
   const cap=24*Math.sqrt(Math.max(0,1-q));
   const bump=(cx,cy,sx,sy)=>Math.exp(-(((x-cx)/sx)**2+((y-cy)/sy)**2));
   return Math.max(0,cap+7*bump(68,101,13,16)+3*bump(37,106,19,19)+3*bump(99,106,19,19)-3*bump(41,86,16,10)-3*bump(94,86,16,10));
 }
 function project(x,y,yaw,pitch){
   if(!valid(yaw,pitch)||!Number.isFinite(x)||!Number.isFinite(y)||x<0||x>W-1||y<0||y>H-1)throw Error('invalid_projection');
   if(yaw===0&&pitch===0)return [x,y];
   const weight=STRENGTH*smooth(x/24)*smooth((W-1-x)/24)*smooth(y/24)*smooth((132-y)/36);
   if(weight===0)return [x,y];
   const dx=x-PX,dy=y-PY,z=depth(x,y),a=yaw*Math.PI/180,b=pitch*Math.PI/180;
   const X=Math.cos(a)*dx+Math.sin(a)*z,Z=-Math.sin(a)*dx+Math.cos(a)*z;
   const Y=Math.cos(b)*dy-Math.sin(b)*Z,zz=Math.sin(b)*dy+Math.cos(b)*Z;
   const k=(F-z)/(F-zz);
   return [x+weight*(PX+X*k-x),y+weight*(PY+Y*k-y)];
 }
 function mesh(yaw,pitch){
   if(!valid(yaw,pitch))throw Error('invalid_axes');
   const xs=[0,12,24,36,48,60,68,76,88,100,112,124,135],ys=[0,12,24,36,48,60,72,84,96,108,120,132,142,146];
   const vertices=ys.flatMap(y=>xs.map(x=>({src:[x,y],dst:project(x,y,yaw,pitch)}))),triangles=[];
   for(let j=0;j<ys.length-1;j++)for(let i=0;i<xs.length-1;i++){const a=j*xs.length+i,b=a+1,c=a+xs.length,d=c+1;triangles.push([a,b,d],[a,d,c]);}
   return {vertices,triangles};
 }
 function cross(a,b,c){return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]);}
 // RC129: scalar raster kernel; keep triangle order, arithmetic order,
 // coverage tolerance and rounding identical to RC128.
 function buildMap(yaw,pitch){
   const m=mesh(yaw,pitch),map=new Int32Array(W*H).fill(-1);
   let remaining=map.length;
   for(const indices of m.triangles){
     const a=m.vertices[indices[0]],b=m.vertices[indices[1]],c=m.vertices[indices[2]];
     const ax=a.dst[0],ay=a.dst[1],bx=b.dst[0],by=b.dst[1],cx=c.dst[0],cy=c.dst[1];
     const cax=cx-ax,cay=cy-ay,det=(bx-ax)*cay-(by-ay)*cax;
     if(det<=0)throw Error('folded_head_triangle');
     const minX=Math.max(0,Math.ceil(Math.min(ax,bx,cx)-1e-8)),maxX=Math.min(W-1,Math.floor(Math.max(ax,bx,cx)+1e-8));
     const minY=Math.max(0,Math.ceil(Math.min(ay,by,cy)-1e-8)),maxY=Math.min(H-1,Math.floor(Math.max(ay,by,cy)+1e-8));
     const asx=a.src[0],asy=a.src[1],bsx=b.src[0],bsy=b.src[1],csx=c.src[0],csy=c.src[1];
     for(let y=minY;y<=maxY;y++){
       const cyy=cy-y,byy=by-y,yay=y-ay;
       for(let x=minX;x<=maxX;x++){
         const index=y*W+x;if(map[index]!==-1)continue;
         const u=((bx-x)*cyy-byy*(cx-x))/det,v=((x-ax)*cay-yay*cax)/det,w=1-u-v;
         if(u< -1e-8||v< -1e-8||w< -1e-8)continue;
         const sx=clamp(Math.round(u*asx+v*bsx+w*csx),0,W-1),sy=clamp(Math.round(u*asy+v*bsy+w*csy),0,H-1);
         map[index]=sy*W+sx;remaining--;
       }
     }
   }
   if(remaining!==0)throw Error('uncovered_head_pixel');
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
 return Object.freeze({depth,project,mesh,cross,warp,valid,W,H,STRENGTH,clearCache,cacheStats});

})();
function checks(api,base,f,original){
 let n=0,frames=0,bytes=0,vertices=0;const check=(v,m)=>{if(!v)throw Error(m);n++},eq=(a,b)=>a.length===b.length&&a.every((x,i)=>x===b[i]);
 const ids=new Uint8ClampedArray(136*147*4);for(let i=0;i<136*147;i++){ids[4*i]=i&255;ids[4*i+1]=(i>>8)&255;ids[4*i+2]=173;ids[4*i+3]=255;}
 const rects=[{x:14,y:70,w:49,h:32},{x:75,y:70,w:49,h:32},{x:45,y:113,w:47,h:27}],alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
 function raw(s){const a=new Uint8Array(Math.floor(s.length*3/4));let j=0,b=0,v=0;for(const c of s){if(c==="=")break;const z=alphabet.indexOf(c);v=(v<<6)|z;b+=6;if(b>=8){b-=8;a[j++]=(v>>b)&255;}}return a.subarray(0,j);}
 function compose(state){const out=new Uint8ClampedArray(original);f.selected(...state).forEach((s,i)=>{const a=raw(s),r=rects[i];for(let y=0;y<r.h;y++)out.set(a.subarray(y*r.w*4,(y+1)*r.w*4),((r.y+y)*136+r.x)*4);});return out;}
 const faces=[[0,0,0,0,0],[-1,1,1,0,.5],[1,-1,0,1,1],[0,0,1,1,.25],[1,1,.5,.5,.75]].map(compose);
 const poses=[];for(const y of [-12,-6,0,6,12])for(const p of [-8,-4,0,4,8])poses.push([y,p]);for(let i=0;i<48;i++)poses.push([12*Math.sin(i*.137),8*Math.cos(i*.231)]);poses.push([1e-9,-1e-9],[-1e-9,1e-9]);
 api.clearCache();base.clearCache();
 for(let i=0;i<poses.length;i++){
   const [y,p]=poses[i],grid=api.projectGrid(y,p),m=base.mesh(y,p);
   check(eq(grid,m.vertices.flatMap(v=>v.dst)),"exact projection "+i);vertices+=m.vertices.length;
   for(const input of [ids,faces[i%faces.length]]){
     const a=api.warp(input,y,p),b=base.warp(input,y,p);
     check(eq(a,b),"exact raster "+i);check(eq(a.subarray(132*544),input.subarray(132*544)),"neck");
     frames++;bytes+=a.length;
   }
 }
 // Publicly returned geometry must not mutate the internal precomputation.
 const before=api.projectGrid(12,8);const external=api.projectGrid(12,8);external.fill(0);const mesh=api.mesh(12,8);mesh.triangles[0][0]=99;mesh.vertices[0].src[0]=99;
 check(eq(api.projectGrid(12,8),before),"isolation");
 const stats=api.cacheStats();check(stats.entries===8&&stats.hits===74&&stats.misses===74,"bounded cache");
 return {assertions:n,poses:poses.length,vertices,frames,bytes,stats};
}
test('RC130 precomputed geometry exactly matches RC129',()=>{const h=read('zoeos_ui/assets/zoe-v510-primary.html'),s=read('character/zoe-v510-facial-registration/register-mouth.cjs');const l=h.split('\n').find(x=>x.startsWith('const layers=')),layers=JSON.parse(l.slice(13,l.lastIndexOf(']')+1));const decode=new Function(s.slice(s.indexOf(' const chars='),s.indexOf(' function png('))+'\nreturn decode')();assert.equal(checks(api,base,f,decode(layers[1].data).pixels).assertions,377);});
