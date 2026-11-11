/* Six separate, reversible source-textured join layers for Zoe v5.10.
 * Original artwork and facial identity remain byte-for-byte unchanged.
 * Layers appear beneath EXISTING pixels only during a real joint bend.
 */
(function(root,factory){
 const api=factory();
 if(typeof module==='object'&&module.exports)module.exports=api;
 else{root.ZoeV510LegTextureExtensions=api;api.attach(root);}
})(typeof globalThis!=='undefined'?globalThis:this,function(){
'use strict';
const W=700,H=1000;
const PLANS=Object.freeze([
 {name:'hipL',side:'L',kind:'hip',index:10,restAnchor:'hipL',x0:259,x1:343,y0:452,y1:531,edge:476,sample:494,extend:'up',maxReach:24},
 {name:'hipR',side:'R',kind:'hip',index:9,restAnchor:'hipR',x0:361,x1:439,y0:452,y1:531,edge:476,sample:494,extend:'up',maxReach:24},
 {name:'thighKneeL',side:'L',kind:'thighKnee',index:10,restAnchor:'hipL',x0:263,x1:341,y0:672,y1:729,edge:702,sample:685,extend:'down',maxReach:26},
 {name:'thighKneeR',side:'R',kind:'thighKnee',index:9,restAnchor:'hipR',x0:363,x1:437,y0:672,y1:729,edge:702,sample:685,extend:'down',maxReach:26},
 {name:'calfKneeL',side:'L',kind:'calfKnee',index:12,restAnchor:'kneeL',x0:276,x1:328,y0:642,y1:719,edge:671,sample:686,extend:'up',maxReach:26},
 {name:'calfKneeR',side:'R',kind:'calfKnee',index:11,restAnchor:'kneeR',x0:372,x1:424,y0:642,y1:719,edge:671,sample:686,extend:'up',maxReach:26}
].map(Object.freeze));
const finite=p=>!!p&&Number.isFinite(p.x)&&Number.isFinite(p.y);
const smooth=t=>{const z=Math.max(0,Math.min(1,t));return z*z*(3-2*z);};
const supported=p=>Number.isInteger(p.x0)&&Number.isInteger(p.x1)
 &&Number.isInteger(p.y0)&&Number.isInteger(p.y1)&&p.x0>=0&&p.x1<=W
 &&p.x1>p.x0&&p.y0>=0&&p.y1<=H&&p.y1>p.y0;
function buildPatch(image,layer,plan,doc){
 if(!supported(plan)||!image||!layer||!doc||typeof doc.createElement!=='function'
   ||!image.complete||image.naturalWidth<10||image.naturalHeight<10)return null;
 const scratch=doc.createElement('canvas');scratch.width=W;scratch.height=H;
 const sc=scratch.getContext('2d',{willReadFrequently:true});if(!sc)return null;
 sc.drawImage(image,layer.x,layer.y);
 const width=plan.x1-plan.x0,height=plan.y1-plan.y0;
 const source=sc.getImageData(plan.x0,plan.y0,width,height).data;
 const canvas=doc.createElement('canvas');canvas.width=width;canvas.height=height;
 const cc=canvas.getContext('2d',{willReadFrequently:true});if(!cc)return null;
 const result=cc.createImageData(width,height),dst=result.data;
 const sy=Math.max(0,Math.min(height-1,Math.round(plan.sample)-plan.y0));
 let filled=0,original=0;
 for(let y=0;y<height;y++){
  const yy=plan.y0+y;
  const beyond=plan.extend==='up'?plan.edge-yy:yy-plan.edge;
  const fade=beyond>0?.74*(1-smooth(beyond/plan.maxReach))
       :.67*(1-smooth(Math.max(0,-beyond)/30));
  if(fade<=0)continue;
  for(let x=0;x<width;x++){
   const i=4*(y*width+x),s=4*(sy*width+x);
   if(source[i+3]>=220){original++;continue;}
   if(source[s+3]<115)continue;
   const normal=Math.abs(x-(width-1)/2)/(width*.5);
   const radial=1-smooth(Math.max(0,(normal-.68)/.25));
   const alpha=Math.min(170,Math.round(source[s+3]*fade*radial));
   if(alpha<12)continue;
   for(let c=0;c<3;c++)dst[i+c]=source[s+c];
   dst[i+3]=alpha;filled++;
  }
 }
 cc.putImageData(result,0,0);
 return {canvas,x:plan.x0,y:plan.y0,width,height,name:plan.name,filled,original};
}
function geometry(plan,anchors,renderPose){
 const rest=anchors?.[plan.restAnchor],solved=renderPose?.[plan.side];
 if(!finite(rest)||!solved)return null;
 const current=plan.kind==='calfKnee'?solved.knee:solved.hip;
 const angle=plan.kind==='calfKnee'?solved.lowerAngle:solved.upperAngle;
 if(!finite(current)||!Number.isFinite(angle)||Math.abs(angle)>Math.PI*1.5)return null;
 return {rest,current,angle};
}
function renderUnderlays(ctx,patches,anchors,renderPose,shift={x:0,y:0}){
 if(!ctx||ctx.canvas?.width!==W||ctx.canvas?.height!==H||!finite(shift))
  return {reason:'invalid_canvas',drawn:0};
 if(!patches||!renderPose)return {reason:'waiting_for_layers_or_ik',drawn:0};
 let drawn=0;
 ctx.save();ctx.setTransform(1,0,0,1,shift.x,shift.y);
 ctx.globalCompositeOperation='destination-over';
 for(const plan of PLANS){
  const patch=patches.get(plan.name),geo=geometry(plan,anchors,renderPose);
  if(!patch||!geo||!patch.filled)continue;
  const solved=renderPose[plan.side];
  const bend=plan.kind==='hip'?Math.abs(solved.upperAngle):
    Math.abs(solved.lowerAngle-solved.upperAngle);
  const weight=smooth((bend-.085)/.22);
  if(weight<=0)continue; // precise original silhouette at rest
  ctx.save();ctx.globalAlpha=weight;
  ctx.translate(geo.current.x,geo.current.y);ctx.rotate(geo.angle);
  ctx.drawImage(patch.canvas,patch.x-geo.rest.x,patch.y-geo.rest.y);
  ctx.restore();drawn++;
 }
 ctx.restore();
 return {reason:drawn?'ok':'no_valid_layers',drawn};
}
function attach(win){
 if(!win||typeof win.draw!=='function'||win.__zoeLegExtensionsAttached)return false;
 let enabled=true,patches=null,lastSource=null;
 function generate(){
  if(patches&&lastSource===imgs)return patches;
  if(typeof document==='undefined'||typeof imgs==='undefined'
    ||typeof layers==='undefined'||PLANS.some(p=>!imgs[p.index]?.complete
       ||!imgs[p.index]?.naturalWidth))return null;
  const next=new Map();
  for(const plan of PLANS){
   const patch=buildPatch(imgs[plan.index],layers[plan.index],plan,document);
   if(!patch||patch.filled<30)return null;
   next.set(plan.name,patch);
  }
  patches=next;lastSource=imgs;return patches;
 }
 const original=win.draw;
 win.draw=function(...args){
  const result=original.apply(this,args);
  if(!enabled)return result;
  try{
   const ps=generate();
   const shift=(typeof walkInitial!=='undefined'&&walkInitial
     &&typeof walkSmoothedRoot!=='undefined'&&walkSmoothedRoot)
      ?walkSmoothedRoot:(typeof appliedRootOffset==='function'
        ?appliedRootOffset():{x:0,y:0});
   const metric=renderUnderlays(ctx,ps,anchors,win.ZoeV510LegRenderPose,shift);
   win.ZoeV510LegExtensionMetrics=Object.freeze({
    mode:metric.reason,drawn:metric.drawn,patches:ps?.size||0,
    source:'original_17_layers'});
  }catch(_){
   enabled=false;win.ZoeV510LegExtensionMetrics=Object.freeze({
    mode:'disabled_due_to_error',drawn:0});
  }
  return result;
 };
 win.__zoeLegExtensionsAttached=true;
 win.ZoeV510LegExtensionsSetEnabled=v=>(enabled=v===true);
 return true;
}
return Object.freeze({PLANS,smooth,buildPatch,geometry,renderUnderlays,attach});
});