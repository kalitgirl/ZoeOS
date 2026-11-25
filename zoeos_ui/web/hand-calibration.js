/* Non-destructive authoring model for canonical hand sprites. */
(function(root,factory){
 const api=factory();
 if(typeof module==='object'&&module.exports)module.exports=api;
 else root.ZoeHandCalibration=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(){
 'use strict';
 const SOURCE_SHA256='8366a42bc6612f4469f27d67700b22c9cd434457ef90a5fdec0d076da2726f86';
 const SPRITES=Object.freeze({
  left:Object.freeze({index:8,x:218,y:497,width:44,height:88,wrist:Object.freeze([22,3])}),
  right:Object.freeze({index:7,x:444,y:497,width:39,height:86,wrist:Object.freeze([21,3])})
 });
 const CHAINS=Object.freeze(Object.fromEntries(['thumb','index','middle','ring','little'].map(d=>[d,Object.freeze(d==='thumb'?['CMC','MCP','IP','tip']:['MCP','PIP','DIP','tip'])])));
 const JOINTS=Object.freeze(Object.entries(CHAINS).flatMap(([digit,chain])=>chain.map(j=>digit+'.'+j)));
 function createDraft(side){
  if(!Object.hasOwn(SPRITES,side))throw Error('Unknown screen side');
  return {schema:'zoe-hand-landmarks-v1',sourceSha256:SOURCE_SHA256,side,
   wrist:[...SPRITES[side].wrist],joints:Object.fromEntries(JOINTS.map(k=>[k,null]))};
 }
 function validPoint(p,s){
  return Array.isArray(p)&&p.length===2&&p.every(Number.isFinite)&&p[0]>=0&&p[0]<s.width&&p[1]>=0&&p[1]<s.height;
 }
 function validate(d){
  if(!d||d.schema!=='zoe-hand-landmarks-v1'||d.sourceSha256!==SOURCE_SHA256||!Object.hasOwn(SPRITES,d.side))throw Error('Unrecognised hand calibration');
  const s=SPRITES[d.side];
  if(!validPoint(d.wrist,s)||d.wrist.some((v,i)=>v!==s.wrist[i]))throw Error('Canonical wrist mismatch');
  if(!d.joints||Object.keys(d.joints).length!==JOINTS.length||!JOINTS.every(k=>Object.hasOwn(d.joints,k)))throw Error('Joint schema mismatch');
  const unresolved=[],hidden=[],degenerate=[];
  for(const k of JOINTS){
   const p=d.joints[k];
   if(p===null)unresolved.push(k);
   else if(p==='hidden')hidden.push(k);
   else if(!validPoint(p,s))throw Error('Invalid joint: '+k);
  }
  for(const [digit,chain] of Object.entries(CHAINS)){
   for(let i=1;i<chain.length;i++){
    const a=d.joints[digit+'.'+chain[i-1]],b=d.joints[digit+'.'+chain[i]];
    if(Array.isArray(a)&&Array.isArray(b)&&Math.hypot(a[0]-b[0],a[1]-b[1])<.5)degenerate.push(digit+'.'+chain[i]);
   }
  }
  return {unresolved,hidden,degenerate,landmarksComplete:!unresolved.length&&!hidden.length&&!degenerate.length,renderReady:false};
 }
 function setJoint(d,key,value){
  validate(d);
  if(!JOINTS.includes(key))throw Error('Unknown joint');
  const next={...d,joints:{...d.joints,[key]:Array.isArray(value)?[...value]:value}};
  validate(next);return next;
 }
 function extractSprites(html){
  if(typeof html!=='string')throw Error('Expected verified source text');
  const prefix='const layers=',i=html.indexOf(prefix),end=html.indexOf('];',i);
  if(i<0||end<0||html.indexOf(prefix,i+prefix.length)!==-1)throw Error('Unexpected layer declaration');
  const layers=JSON.parse(html.slice(i+prefix.length,end+1));
  const out={};
  for(const [side,s] of Object.entries(SPRITES)){
   const l=layers[s.index];
   if(!l||l.name!=='Hand · screen '+side||l.x!==s.x||l.y!==s.y||l.w!==s.width||l.h!==s.height||
      typeof l.data!=='string'||!/^data:image\/png;base64,[A-Za-z0-9+/]+={0,2}$/.test(l.data))throw Error('Unexpected hand layer '+side);
   out[side]=l.data;
  }
  return out;
 }
 return Object.freeze({SOURCE_SHA256,SPRITES,CHAINS,JOINTS,createDraft,validate,setJoint,extractSprites});
});
