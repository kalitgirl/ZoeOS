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
 // RC130: immutable source topology and relief; exact frame-local projection.
 const XS=[0,12,24,36,48,60,68,76,88,100,112,124,135],YS=[0,12,24,36,48,60,72,84,96,108,120,132,142,146];
 const sourceVertices=YS.flatMap(y=>XS.map(x=>({
   x,y,dx:x-PX,dy:y-PY,z:depth(x,y),
   weight:STRENGTH*smooth(x/24)*smooth((W-1-x)/24)*smooth(y/24)*smooth((132-y)/36)
 })));
 const topology=[];
 for(let j=0;j<YS.length-1;j++)for(let i=0;i<XS.length-1;i++){const a=j*XS.length+i,b=a+1,c=a+XS.length,d=c+1;topology.push(a,b,d,a,d,c);}
 function projectGrid(yaw,pitch){
   if(!valid(yaw,pitch))throw Error('invalid_axes');
   const a=yaw*Math.PI/180,b=pitch*Math.PI/180,ca=Math.cos(a),sa=Math.sin(a),cb=Math.cos(b),sb=Math.sin(b);
   const xy=new Float64Array(sourceVertices.length*2);
   for(let i=0;i<sourceVertices.length;i++){
     const {x,y,dx,dy,z,weight}=sourceVertices[i];
     if(weight===0||(yaw===0&&pitch===0)){xy[2*i]=x;xy[2*i+1]=y;continue;}
     const X=ca*dx+sa*z,Z=-sa*dx+ca*z,Y=cb*dy-sb*Z,zz=sb*dy+cb*Z,k=(F-z)/(F-zz);
     xy[2*i]=x+weight*(PX+X*k-x);xy[2*i+1]=y+weight*(PY+Y*k-y);
   }
   return xy;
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
   const xy=projectGrid(yaw,pitch),map=new Int32Array(W*H).fill(-1);
   let remaining=map.length;
   for(let j=0;j<topology.length;j+=3){
     const ai=topology[j],bi=topology[j+1],ci=topology[j+2],a=sourceVertices[ai],b=sourceVertices[bi],c=sourceVertices[ci];
     const ax=xy[2*ai],ay=xy[2*ai+1],bx=xy[2*bi],by=xy[2*bi+1],cx=xy[2*ci],cy=xy[2*ci+1];
     const cax=cx-ax,cay=cy-ay,det=(bx-ax)*cay-(by-ay)*cax;
     if(det<=0)throw Error('folded_head_triangle');
     const minX=Math.max(0,Math.ceil(Math.min(ax,bx,cx)-1e-8)),maxX=Math.min(W-1,Math.floor(Math.max(ax,bx,cx)+1e-8));
     const minY=Math.max(0,Math.ceil(Math.min(ay,by,cy)-1e-8)),maxY=Math.min(H-1,Math.floor(Math.max(ay,by,cy)+1e-8));
     const asx=a.x,asy=a.y,bsx=b.x,bsy=b.y,csx=c.x,csy=c.y;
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
 return Object.freeze({depth,project,mesh,cross,warp,valid,W,H,STRENGTH,clearCache,cacheStats,projectGrid});

})();
function checks(api,base,f,original){
 let n=0,frames=0,bytes=0;const check=(v,m)=>{if(!v)throw Error(m);n++},eq=(a,b)=>a.length===b.length&&a.every((x,i)=>x===b[i]);
 const ids=new Uint8ClampedArray(136*147*4);for(let i=0;i<136*147;i++){ids[4*i]=i&255;ids[4*i+1]=(i>>8)&255;ids[4*i+2]=173;ids[4*i+3]=255;}
 const rects=[{x:14,y:70,w:49,h:32},{x:75,y:70,w:49,h:32},{x:45,y:113,w:47,h:27}],alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
 function raw(s){const a=new Uint8Array(Math.floor(s.length*3/4));let j=0,b=0,v=0;for(const c of s){if(c==="=")break;const z=alphabet.indexOf(c);v=(v<<6)|z;b+=6;if(b>=8){b-=8;a[j++]=(v>>b)&255;}}return a.subarray(0,j);}
 function compose(state){const out=new Uint8ClampedArray(original);f.selected(...state).forEach((s,i)=>{const a=raw(s),r=rects[i];for(let y=0;y<r.h;y++)out.set(a.subarray(y*r.w*4,(y+1)*r.w*4),((r.y+y)*136+r.x)*4);});return out;}
 const faces=[[0,0,0,0,0],[-1,1,1,0,.5],[1,-1,0,1,1],[0,0,1,1,.25],[1,1,.5,.5,.75]].map(compose);
 const poses=[];for(const y of [-12,-6,0,6,12])for(const p of [-8,-4,0,4,8])poses.push([y,p]);for(let i=0;i<60;i++)poses.push([12*Math.sin(i*.137),8*Math.cos(i*.231)]);poses.push([1e-9,-1e-9],[-1e-9,1e-9]);
 api.clearCache();base.clearCache();
 for(let i=0;i<poses.length;i++){
   const [y,p]=poses[i];
   for(const input of [ids,faces[i%faces.length]]){
     const a=api.warp(input,y,p),b=base.warp(input,y,p);
     check(eq(a,b),"exact raster "+i);check(eq(a.subarray(132*544),input.subarray(132*544)),"neck");
     frames++;bytes+=a.length;
   }
 }
 const stats=api.cacheStats(),regions=api.regionStats();
 check(stats.entries===8&&stats.hits===86&&stats.misses===86,"bounded cache");
 check(regions.fixedTriangles+regions.dynamicTriangles===312&&regions.fixedTriangles>0,"partition");
 check(regions.fixedCoverageBytes===regions.fixedSamples*2,"memory");
 return {assertions:n,poses:poses.length,frames,bytes,stats,regions};
}
test('RC131 exact fixed-region replay matches RC130',()=>{const h=read('zoeos_ui/assets/zoe-v510-primary.html'),s=read('character/zoe-v510-facial-registration/register-mouth.cjs');const l=h.split('\n').find(x=>x.startsWith('const layers=')),layers=JSON.parse(l.slice(13,l.lastIndexOf(']')+1));const decode=new Function(s.slice(s.indexOf(' const chars='),s.indexOf(' function png('))+'\nreturn decode')();assert.equal(checks(api,base,f,decode(layers[1].data).pixels).assertions,351);});
