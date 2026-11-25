/* Visible-pixel ownership for hand authoring; never invents occluded surfaces. */
(function(root,factory){
 const api=factory();
 if(typeof module==='object'&&module.exports)module.exports=api;
 else root.ZoeHandSurfaces=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(){
 'use strict';
 const PARTS=Object.freeze(['palm','thumb','index','middle','ring','little']);
 function check(width,height,rgba){
  if(!Number.isInteger(width)||!Number.isInteger(height)||width<1||height<1||width>44||height>88||!rgba||rgba.length!==width*height*4)throw Error('Invalid sprite');
 }
 function seed(width,height,rgba){
  check(width,height,rgba);
  return {width,height,labels:Array(width*height).fill(0)};
 }
 function audit(draft,rgba){
  const {width,height,labels}=draft||{};check(width,height,rgba);
  if(!Array.isArray(labels)||labels.length!==width*height||!labels.every(v=>Number.isInteger(v)&&v>=0&&v<64))throw Error('Invalid ownership labels');
  let visible=0,unassigned=0,overlap=0,outside=0;
  const counts=Object.fromEntries(PARTS.map(p=>[p,0]));
  for(let i=0;i<labels.length;i++){
   const v=labels[i],alpha=rgba[i*4+3];
   if(!alpha){if(v)outside++;continue;}
   visible++;
   if(!v)unassigned++;
   else if(v&(v-1))overlap++;
   else counts[PARTS[Math.log2(v)]]++;
  }
  const missingParts=PARTS.filter(p=>counts[p]===0);
  return {visible,unassigned,overlap,outside,counts,missingParts,complete:visible>0&&!unassigned&&!overlap&&!outside&&!missingParts.length,renderReady:false};
 }
 function paint(draft,rgba,x,y,radius,part){
  audit(draft,rgba);
  if(![x,y,radius].every(Number.isFinite)||radius<=0||radius>16||(part!==null&&!PARTS.includes(part)))throw Error('Invalid brush');
  const labels=draft.labels.slice(),value=part===null?0:1<<PARTS.indexOf(part);
  for(let yy=0;yy<draft.height;yy++)for(let xx=0;xx<draft.width;xx++){
   const i=yy*draft.width+xx;
   if(rgba[i*4+3]>0&&Math.hypot(xx+.5-x,yy+.5-y)<=radius)labels[i]=value;
  }
  return {...draft,labels};
 }
 function separate(draft,rgba){
  if(!audit(draft,rgba).complete)throw Error('Visible surface ownership incomplete or conflicting');
  const result=Object.fromEntries(PARTS.map(p=>[p,new Uint8ClampedArray(rgba.length)]));
  for(let i=0;i<draft.labels.length;i++){
   const v=draft.labels[i];if(!v)continue;
   const out=result[PARTS[Math.log2(v)]];
   for(let c=0;c<4;c++)out[i*4+c]=rgba[i*4+c];
  }
  return result;
 }
 return Object.freeze({PARTS,seed,audit,paint,separate});
});
