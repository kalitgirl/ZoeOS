/* Semantic finger targets and bounded screen-plane wrist rotation. */
(function(root,factory){
 const api=factory();
 if(typeof module==='object'&&module.exports)module.exports=api;
 else root.ZoeHandArticulation=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(){
 'use strict';
 const LIMITS=Object.freeze({finger:Object.freeze([90,110,90]),thumb:Object.freeze([55,80]),wrist:20});
 const digits=['index','middle','ring','little'];
 function hand(gesture){
  const result={};
  for(const name of digits){
   const extended=gesture==='point'&&name==='index';
   result[name]=Object.freeze(extended?[0,0,0]:gesture==='point'?[60,85,55]:gesture==='wave'?[5,8,5]:[12,20,12]);
  }
  result.thumb=Object.freeze(gesture==='point'?[25,35]:[10,15]);
  return Object.freeze(result);
 }
 function targets(state={}){
  const gesture=state?.gesture,side=state?.pointSide==='left'?'left':'right';
  const active=state?.moving!==true&&!state?.paused&&!state?.suspended;
  const kind=active&&['point','wave'].includes(gesture)?gesture:'relaxed';
  const selected=kind==='wave'?'right':side;
  const clock=Number.isFinite(state?.clock)?state.clock:0;
  // This is screen-plane sprite rotation, not anatomical wrist flexion.
  const wrist=kind==='wave'?12*Math.sin(clock*8):0;
  return Object.freeze({left:hand(selected==='left'?kind:'relaxed'),right:hand(selected==='right'?kind:'relaxed'),
   wrist:Object.freeze({left:selected==='left'?wrist:0,right:selected==='right'?wrist:0})});
 }
 function normalizeWrist(value){
  if(!value||!['left','right'].every(k=>typeof value[k]==='number'&&Number.isFinite(value[k])&&Math.abs(value[k])<=LIMITS.wrist))return {left:0,right:0};
  return {left:value.left,right:value.right};
 }
 return Object.freeze({LIMITS,targets,normalizeWrist});
});
