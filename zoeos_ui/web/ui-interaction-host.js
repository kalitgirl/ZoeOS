/* Opt-in DOM adapter. Reads geometry only; never clicks or edits the DOM. */
(function(root,factory){
  if(typeof module==='object'&&module.exports)module.exports=factory;
  else root.ZoeUIInteractionHost=factory;
})(typeof globalThis!=='undefined'?globalThis:this,function create({doc,rig,planner,sequence,readArm,readPanels,approach=()=>null}={}){
  if(!doc?.getElementById||!doc?.elementFromPoint||!rig?.snapshot||!planner?.plan||!sequence?.create||typeof readArm!=='function'||typeof readPanels!=='function'||typeof approach!=='function')throw new Error('invalid_interaction_host');
  const targets=new Map();let active=null;
  function register(id,{ownerAuthorized=false}={}){
    if(ownerAuthorized!==true||typeof id!=='string'||!id||id.length>100||targets.size>=32)return false;
    const element=doc.getElementById(id);
    if(!element||element.id==='zoeAvatar')return false;
    targets.set(id,element);return true;
  }
  function unregister(id){return targets.delete(id);}
  function measure(id){
    const element=targets.get(id),win=doc.defaultView;
    if(!element||!element.isConnected||doc.hidden||!win||doc.getElementById(id)!==element)return null;
    const r=element.getBoundingClientRect();
    if(![r.left,r.top,r.width,r.height,win.innerWidth,win.innerHeight].every(Number.isFinite)||r.width<=0||r.height<=0||win.innerWidth<=0||win.innerHeight<=0)return null;
    const x=r.left+r.width/2,y=r.top+r.height/2;
    if(x<0||y<0||x>=win.innerWidth||y>=win.innerHeight)return null;
    for(let node=element;node;node=node.parentElement){const s=win.getComputedStyle(node);if(node.hidden||s.visibility!=='visible'||s.display==='none'||Number(s.opacity)===0)return null;}
    const hit=doc.elementFromPoint(x,y);
    if(!hit||(hit!==element&&!element.contains(hit)))return null;
    return {target:{x,y},viewport:{left:0,top:0,width:win.innerWidth,height:win.innerHeight}};
  }
  function readPlan(){
    const m=measure(active);if(!m)return {status:'blocked',reason:'target_unavailable'};
    const avatar=doc.getElementById('zoeAvatar')?.getBoundingClientRect();
    const arm=readArm();const panels=readPanels();
    if(!avatar||!arm||!Array.isArray(panels))return {status:'blocked',reason:'geometry_unavailable'};
    return planner.plan({action:'reach',avatar,arm,panels,...m,reducedMotion:doc.defaultView.matchMedia?.('(prefers-reduced-motion: reduce)').matches===true});
  }
  const controller=sequence.create({rig,readPlan,approach:p=>measure(active)?approach(p):null});
  async function pointAt(id,{ownerAuthorized=false,signal}={}){
    if(ownerAuthorized!==true)return {status:'blocked',reason:'authorization_required'};
    if(active!==null||!measure(id))return {status:'blocked',reason:'target_unavailable'};
    active=id;try{return await controller.run({ownerAuthorized:true,signal});}finally{active=null;}
  }
  return Object.freeze({register,unregister,measure,pointAt});
});
