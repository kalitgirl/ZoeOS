/* RC119: review-only depth proxy for original 136x147 head. No live activation. */
(function(root,factory){
 const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;
 else root.ZoeHeadDepthCandidate=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(){
 'use strict';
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
});
