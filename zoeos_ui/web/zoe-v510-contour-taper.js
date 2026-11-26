/* Zoe v5.10 / Stage 4: reversible, source-pixel thigh and calf contour binding.
 * Original signed sprites and the canonical neutral proportions remain intact.
 */
(function(root,factory){
 const api=factory();
 if(typeof module==='object'&&module.exports)module.exports=api;
 else {root.ZoeV510ContourTaper=api;api.attach(root);}
})(typeof globalThis!=='undefined'?globalThis:this,function(){
'use strict';
const LAYERS=Object.freeze({
 9:Object.freeze({side:'R',kind:'thigh',angle:'hr'}),
 10:Object.freeze({side:'L',kind:'thigh',angle:'hl'}),
 11:Object.freeze({side:'R',kind:'calf',angle:'kr'}),
 12:Object.freeze({side:'L',kind:'calf',angle:'kl'})
});
const PROFILES=Object.freeze({
 thigh:Object.freeze([[0,1],[.08,1.026],[.28,1.022],[.48,1],[.7,.978],[.88,.963],[1,1]]),
 calf:Object.freeze([[0,1],[.09,1.027],[.23,1.049],[.42,1.036],[.59,1],[.79,.981],[.92,.967],[1,1]])
});
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
const smooth=t=>{const x=clamp(t,0,1);return x*x*(3-2*x);};
const bendStrength=angle=>Number.isFinite(angle)?smooth((Math.abs(angle)-5)/37):0;
function rowScale(kind,t,strength){
 const nodes=PROFILES[kind];
 if(!nodes||!Number.isFinite(t)||!Number.isFinite(strength))return 1;
 const a=clamp(t,0,1),weight=clamp(strength,0,1);
 for(let i=1;i<nodes.length;i++)if(a<=nodes[i][0]){
  const p=nodes[i-1],q=nodes[i],v=smooth((a-p[0])/(q[0]-p[0]));
  return clamp(1+weight*((p[1]*(1-v)+q[1]*v)-1),.955,1.055);
 }
 return 1;
}
function rowCenters(data,width,height){
 if(!(data instanceof Uint8ClampedArray)||data.length!==width*height*4)return null;
 const centers=new Float32Array(height);
 let known=0;
 for(let y=0;y<height;y++){
  let sx=0,alpha=0;
  for(let x=0;x<width;x++){
   const a=data[(y*width+x)*4+3];
   if(a>48){sx+=a*x;alpha+=a;}
  }
  centers[y]=alpha>0?sx/alpha:NaN;
  if(alpha>0)known++;
 }
 if(known<height*.55)return null;
 for(let i=0;i<height;i++)if(!Number.isFinite(centers[i])){
  let a=i-1,b=i+1;
  while(a>=0&&!Number.isFinite(centers[a]))a--;
  while(b<height&&!Number.isFinite(centers[b]))b++;
  centers[i]=a>=0?centers[a]:b<height?centers[b]:(width-1)/2;
 }
 const filtered=new Float32Array(height);
 for(let y=0;y<height;y++){
  let sum=0;
  for(let d=-3;d<=3;d++)sum+=centers[clamp(y+d,0,height-1)];
  filtered[y]=sum/7;
 }
 return filtered;
}
function warpRGBA(src,width,height,kind,strength){
 if(!(src instanceof Uint8ClampedArray)||src.length!==width*height*4
   ||!Number.isInteger(width)||!Number.isInteger(height)
   ||width<12||height<48||width>512||height>512||!PROFILES[kind]
   ||!Number.isFinite(strength))return null;
 const weight=clamp(strength,0,1);
 if(weight===0)return new Uint8ClampedArray(src);
 const centers=rowCenters(src,width,height);
 if(!centers)return null;
 const dst=new Uint8ClampedArray(src.length);
 for(let y=0;y<height;y++){
  const scale=rowScale(kind,y/(height-1),weight),center=centers[y];
  for(let x=0;x<width;x++){
   const sx=center+(x-center)/scale,base=(y*width+x)*4;
   if(sx<0||sx>width-1)continue;
   const l=Math.floor(sx),r=Math.min(width-1,l+1),t=sx-l;
   const la=src[(y*width+l)*4+3],ra=src[(y*width+r)*4+3],a=la*(1-t)+ra*t;
   if(a<.4)continue;
   dst[base+3]=Math.round(a);
   for(let k=0;k<3;k++){
    const lp=src[(y*width+l)*4+k]*la,rp=src[(y*width+r)*4+k]*ra;
    dst[base+k]=clamp(Math.round((lp*(1-t)+rp*t)/a),0,255);
   }
  }
 }
 return dst;
}
function attach(win){
 if(!win||typeof win.drawTexturedLimb!=='function'||win.__zoeContourTaperAttached)return false;
 const original=win.drawTexturedLimb,cache=new Map();
 let enabled=true,applied=0,skips=0,generateErrors=0;
 function texture(idx,bin){
  const key=idx+':'+bin;
  if(cache.has(key))return cache.get(key);
  if(typeof document==='undefined'||typeof imgs==='undefined'
    ||!imgs[idx]?.complete||!imgs[idx]?.naturalWidth)return null;
  const source=imgs[idx],width=source.naturalWidth,height=source.naturalHeight;
  if(width<12||height<48)return null;
  try{
   const canvas=document.createElement('canvas');canvas.width=width;canvas.height=height;
   const context=canvas.getContext('2d',{willReadFrequently:true});
   context.drawImage(source,0,0);
   const pixels=context.getImageData(0,0,width,height);
   const warped=warpRGBA(pixels.data,width,height,LAYERS[idx].kind,bin/8);
   if(!warped)return null;
   pixels.data.set(warped);context.putImageData(pixels,0,0);
   const image=new win.Image();image.src=canvas.toDataURL('image/png');
   cache.set(key,image);return image;
  }catch(_){generateErrors++;return null;}
 }
 win.drawTexturedLimb=function(idx,ox,oy){
  const plan=LAYERS[idx];
  if(!enabled||!plan||typeof vals==='undefined'
    ||!document.getElementById('limbWarp')?.checked)
    return original.call(this,idx,ox,oy);
  const bin=Math.round(bendStrength(vals[plan.angle])*8);
  if(bin===0)return original.call(this,idx,ox,oy);
  const image=texture(idx,bin);
  if(!image?.complete||!image.naturalWidth){skips++;return original.call(this,idx,ox,oy);}
  const previous=imgs[idx];imgs[idx]=image;
  try{const result=original.call(this,idx,ox,oy);applied++;return result;}
  finally{imgs[idx]=previous;}
 };
 win.__zoeContourTaperAttached=true;
 win.ZoeV510ContourTaperSetEnabled=v=>(enabled=v===true);
 win.ZoeV510ContourTaperMetrics=()=>Object.freeze({enabled,applied,skips,generateErrors,cached:cache.size});
 return true;
}
return Object.freeze({LAYERS,PROFILES,bendStrength,rowScale,rowCenters,warpRGBA,attach});
});