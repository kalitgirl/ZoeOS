/* RC148: authoring guides and review-only texture continuity audit.
 * Coordinates are proposed, not measured anatomy. No artwork is generated
 * or activated. Pixel audit is separate from digest and visual approval. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.ZoeDigitAuthoringReview=api;})(globalThis,function(){
 'use strict';
 const W=160,H=180,S=64,ORIGIN=[80,20],rad={thumb:6,index:5.4,middle:5.8,ring:5.2,little:4.5};
 const point=(p)=>[ORIGIN[0]-p[0]*S,ORIGIN[1]+p[1]*S];
 function template(skeleton,side){
   if(!['L','R'].includes(side))throw Error('invalid_side');
   const chains=skeleton.forward(skeleton.neutral(),side);
   const layers=[{name:'palm',parent:null,order:0,joints:[ORIGIN.slice()],radius:0}];
   for(const [i,name] of skeleton.names.entries()){
     const joints=chains[name].map(point);
     layers.push({name,parent:'palm',order:i+1,joints,radius:rad[name],attachmentRadius:rad[name]+3});
   }
   return {schema:'zoe-hand-digits-authoring-v1',side,units:'source-pixels',width:W,height:H,approval:'unapproved-template',activationAllowed:false,layers};
 }
 // Projected whole-digit ordering is a deterministic review hint only.
 // Crossing or self-occluding segments require a future per-segment solution.
 function order(skeleton,pose,side){
   const chains=skeleton.forward(pose,side);
   return ['palm',...skeleton.names.map((name,i)=>({name,i,z:chains[name].slice(1).reduce((a,p)=>a+p[2],0)/3})).sort((a,b)=>a.z-b.z||a.i-b.i).map(x=>x.name)];
 }
 function audit(regionsApi,manifest,textures){
   const structural=regionsApi.validateManifest(manifest);
   if(!structural.valid)return {passed:false,activationAllowed:false,errors:structural.errors,layers:[]};
   const w=manifest.width,h=manifest.height,n=w*h*4,errors=[],stats=[];
   // All image planes are expected to be full-size RGBA in common source coordinates.
   for(const l of manifest.layers){
     const a=textures?.[l.name];
     if(!(a instanceof Uint8Array||a instanceof Uint8ClampedArray)||a.length!==n)errors.push('invalid_pixels:'+l.name);
   }
   if(errors.length)return {passed:false,activationAllowed:false,errors,layers:[]};
   const palm=textures.palm,opaque=(a,i)=>a[4*i+3]>=128;
   const at=(a,x,y)=>x>=0&&x<w&&y>=0&&y<h&&opaque(a,y*w+x);
   function neighbourhood(a,p,r){
     const [cx,cy]=p;let count=0;
     for(let y=Math.max(0,Math.floor(cy-r));y<=Math.min(h-1,Math.ceil(cy+r));y++)for(let x=Math.max(0,Math.floor(cx-r));x<=Math.min(w-1,Math.ceil(cx+r));x++)if((x+.5-cx)**2+(y+.5-cy)**2<=r*r&&at(a,x,y))count++;
     return count;
   }
   function components(a){
     const seen=new Uint8Array(w*h);let count=0;
     for(let i=0;i<seen.length;i++){if(seen[i]||!opaque(a,i))continue;count++;const q=[i];seen[i]=1;
       for(let j=0;j<q.length;j++){const p=q[j],x=p%w,y=Math.floor(p/w);for(const [xx,yy] of [[x-1,y],[x+1,y],[x,y-1],[x,y+1]]){const k=yy*w+xx;if(xx>=0&&xx<w&&yy>=0&&yy<h&&!seen[k]&&opaque(a,k)){seen[k]=1;q.push(k);}}}
     }return count;
   }
   const root=manifest.layers.find(l=>l.name==='palm');
   if(neighbourhood(palm,root.joints[0],3)===0)errors.push('wrist_uncovered');
   if(components(palm)!==1)errors.push('palm_disconnected');
   for(const l of manifest.layers.filter(l=>l.name!=='palm')){
     const a=textures[l.name],base=l.joints[0],radius=9;let overlap=0,diff=0,farOverlap=0,opaqueCount=0;
     for(let i=0;i<w*h;i++){if(!opaque(a,i))continue;opaqueCount++;if(!opaque(palm,i))continue;
       const x=i%w+.5,y=Math.floor(i/w)+.5;
       if((x-base[0])**2+(y-base[1])**2<=radius*radius){overlap++;for(let c=0;c<3;c++)diff+=Math.abs(a[4*i+c]-palm[4*i+c]);}else farOverlap++;
     }
     const meanRGBDelta=overlap?diff/(3*overlap):null,jointCoverage=l.joints.map(p=>neighbourhood(a,p,3)),componentCount=components(a);
     if(overlap<8)errors.push('insufficient_palm_overlap:'+l.name);
     if(meanRGBDelta!==null&&meanRGBDelta>24)errors.push('skin_colour_discontinuity:'+l.name);
     if(jointCoverage.some(n=>n===0))errors.push('uncovered_joint:'+l.name);
     if(componentCount!==1)errors.push('digit_disconnected:'+l.name);
     stats.push({name:l.name,opaqueCount,overlap,meanRGBDelta,farOverlap,jointCoverage,componentCount});
   }
   // The audit cannot verify unseen surfaces, digests, or visual approval.
   return {passed:errors.length===0,activationAllowed:false,errors,layers:stats};
 }
 return Object.freeze({template,order,audit});
});
