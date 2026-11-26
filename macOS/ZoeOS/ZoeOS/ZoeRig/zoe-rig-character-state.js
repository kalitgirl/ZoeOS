/* Read-only cross-branch character-state adapter; no joint or artwork writes. */
(function(root){
  'use strict';
  const methods={engine:['ZoeCharacterEngine','status'],knees:['ZoeKneeAnatomy','status'],
    legs:['ZoeLegGeometry','status'],hands:['ZoeHandOrientation','status'],
    alignment:['ZoeLiveAlignment','status'],hairMotion:['ZoeSecondaryMotion','status'],
    styles:['ZoeStyles','status'],upper:['ZoeUpperPerformance','status'],
    dynamics:['ZoeCharacterDynamics','status']};
  const bool=v=>typeof v==='boolean'?v:null;
  const finite=v=>Number.isFinite(v)?v:null;
  function snapshot(api){
    const readings={},capabilities={},errors=[];
    for(const [key,[name,method]] of Object.entries(methods)){
      const p=api[name];
      capabilities[key]=typeof p?.[method]==='function';
      if(!capabilities[key])continue;
      try{readings[key]=p[method]();}catch(e){errors.push(key);}
    }
    const e=readings.engine,k=readings.knees,l=readings.legs,a=readings.alignment,
      u=readings.upper,s=readings.styles,h=readings.hairMotion,d=readings.dynamics;
    const owner=typeof d?.owner==='string'&&['preview','editor','surface-transfer','elevated-walk','interface-contact','seated','elevated-rest','ground-walk','ground-rest'].includes(d.owner)?d.owner:null;
    const conflict=e?.active===true&&u?.playing===true;
    const side=key=>({valid:bool(k?.[key]?.valid),turn:finite(k?.[key]?.turn),
      attachmentError:finite(l?.legs?.[key]?.rigidAttachmentError),clamped:bool(l?.legs?.[key]?.clamped)});
    const style=s&&['original','lilac','rose','plum'].includes(s.hair)&&['original','softRose','berry'].includes(s.makeup)
      &&['original','lilac_layered_waves'].includes(s.haircut)
      ?{hair:s.hair,makeup:s.makeup,haircut:s.haircut}:null;
    const missing=Object.keys(capabilities).filter(key=>!capabilities[key]);
    return {schema:1,rigVersion:typeof e?.version==='string'?e.version.slice(0,24):null,
      session:Number.isSafeInteger(e?.session)?e.session:null,
      clock:finite(e?.animation?.time),engineActive:bool(e?.active),owner,conflict,
      capabilities,missing,errors,knees:{L:side('L'),R:side('R')},
      alignment:{active:bool(a?.active),ready:bool(a?.ready)},
      upperPlaying:bool(u?.playing),hairMotion:bool(h?.enabled),style,
      footIK:bool(api.document?.getElementById('sceneFootIK')?.checked),
      // A status report is not visual validation or permission to promote a rig.
      promotionReady:false};
  }
  function reviewGate(s){
    const blockers=[];
    if(!s.capabilities.engine||s.errors.length)blockers.push('Missing or failing status provider');
    if(s.conflict)blockers.push('Competing upper-body and unified animation owners');
    if(s.knees.L.valid!==true||s.knees.R.valid!==true)blockers.push('Bilateral knee checks unavailable or invalid');
    if(s.footIK!==true)blockers.push('Scene foot IK disabled or unavailable');
    for(const key of ['alignment','hands','upper','styles','hairMotion']){
      if(!s.capabilities[key])blockers.push('Missing '+key+' interface');
    }
    if(s.alignment.active!==true||s.alignment.ready!==true)blockers.push('Live body alignment not ready and active');
    if(!s.style)blockers.push('Style snapshot unavailable');
    if(s.hairMotion!==true)blockers.push('Secondary motion not enabled');
    return {status:blockers.length?'blocked':'diagnostics-present',blockers,
      promotionReady:false,reason:'Visual continuity, foot orientation, lashes, contact and native playback require separate validation'};
  }
  if(typeof module!=='undefined'&&module.exports)module.exports={snapshot,reviewGate};
  else {
    root.ZoeRigCharacterState=Object.freeze({snapshot:()=>snapshot(root),reviewGate:()=>reviewGate(snapshot(root))});
    const section=root.document.createElement('section');
    section.style.cssText='padding:12px;margin:12px;border:1px solid #bfa5df;border-radius:10px;background:#f3ebfa;color:#30203c';
    const heading=root.document.createElement('h2');heading.textContent='Unified character reconciliation';
    const button=root.document.createElement('button');button.textContent='Check current rig state';
    const output=root.document.createElement('pre');output.style.whiteSpace='pre-wrap';output.setAttribute('role','status');
    button.onclick=()=>{const s=snapshot(root);output.textContent=JSON.stringify({state:s,gate:reviewGate(s)},null,2);};
    section.append(heading,button,output);root.document.body.prepend(section);button.onclick();
  }
})(typeof window!=='undefined'?window:globalThis);
