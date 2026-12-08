/* RC124: review-only native viseme mapping and local registered-mouth shaping.
 * Uses original registered aperture textures; does not infer phoneme timing,
 * synthesise teeth/tongue or claim anatomical jaw geometry. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.ZoeVisemeCandidate=api;})(globalThis,function(){
 'use strict';
 const visemeRows={REST:[0,0,0,0,0,0],MBP:[0,0,0,.05,0,0],FV:[.12,.02,.05,.15,0,0],TH:[.22,.12,.12,.12,0,0],TD:[.22,.08,.14,.12,0,0],KG:[.42,.12,.20,0,0,0],CH:[.27,.10,.14,-.20,.38,0],SZ:[.10,.12,.08,.65,0,0],N:[.16,.05,.12,.15,0,0],R:[.22,.08,.12,-.15,.38,0],L:[.30,.12,.20,.15,0,0],A:[.90,.45,.60,.10,0,0],E:[.43,.25,.26,.62,0,.12],I:[.20,.18,.13,.82,0,.14],O:[.63,.28,.35,-.25,.78,0],U:[.28,.10,.16,-.35,.95,0]};
 const phonemeGroups={REST:'SIL SP PAU REST',MBP:'M B P',FV:'F V',TH:'TH DH',TD:'T D',KG:'K G NG HH',CH:'CH JH SH ZH',SZ:'S Z',N:'N',R:'R ER',L:'L',A:'AA AE AH AW AY',E:'EH EY',I:'IH IY Y',O:'AO OW OY',U:'UH UW W'};
 const names=Object.freeze(Object.keys(visemeRows));
 function fromPhoneme(p){
   if(typeof p!=='string'||p.length>12)throw Error('invalid_phoneme');
   const token=p.trim().toUpperCase().replace(/[012]$/,'');
   for(const [name,group] of Object.entries(phonemeGroups))if(group.split(' ').includes(token))return name;
   throw Error('unsupported_phoneme');
 }
 function state(name){
   if(!Object.hasOwn(visemeRows,name))throw Error('invalid_viseme');
   const [jaw,upperLip,lowerLip,spread,round]=visemeRows[name];
   return {opening:jaw,spread,round,upperLip,lowerLip,closed:name==='MBP'||name==='REST'};
 }
 const clamp=(x,a,b)=>Math.max(a,Math.min(b,x)),ease=x=>{x=clamp(x,0,1);return x*x*(3-2*x);};
 function warp(src,name){
   if(!(src instanceof Uint8Array||src instanceof Uint8ClampedArray)||src.length!==136*147*4)throw Error('invalid_face_pixels');
   const s=state(name),out=new Uint8ClampedArray(src);
   // The original registered closed-mouth texture owns MBP/REST exactly.
   if(s.closed)return out;
   const cx=68,cy=124;
   for(let y=115;y<131;y++)for(let x=46;x<91;x++){
     const w=(1-ease(Math.abs(x-cx)/23))*Math.sin(Math.PI*(y-114)/18);
     const width=1+w*(.18*s.spread-.20*s.round);
     const sx=clamp(cx+(x-cx)/width,45,91),sy=clamp(y-w*(y<cy?s.upperLip:-s.lowerLip)*.9,114,131);
     const ix=Math.floor(sx),iy=Math.floor(sy),fx=sx-ix,fy=sy-iy;
     const ids=[(iy*136+ix)*4,(iy*136+ix+1)*4,((iy+1)*136+ix)*4,((iy+1)*136+ix+1)*4],weights=[(1-fx)*(1-fy),fx*(1-fy),(1-fx)*fy,fx*fy],o=(y*136+x)*4;
     if(!src[o+3]||ids.some(i=>!src[i+3]))continue;
     for(let k=0;k<3;k++)out[o+k]=ids.reduce((sum,id,i)=>sum+weights[i]*src[id+k],0);
   }
   return out;
 }
 function create(doc=document){
   const canvas=doc.createElement('canvas');canvas.width=136;canvas.height=147;const ctx=canvas.getContext('2d');
   if(!ctx)throw Error('viseme_canvas_unavailable');
   return {render(source,name){const s=state(name);if(s.closed)return source;if(source.width!==136||source.height!==147)throw Error('invalid_face_canvas');
     ctx.putImageData(new ImageData(warp(source.getContext('2d').getImageData(0,0,136,147).data,name),136,147),0,0);return canvas;}};
 }
 function attach(h,source){
   if(typeof source!=='string'||source.length>20000||/<\/script/i.test(source))throw Error('invalid_viseme_source');
   const marker='<script>\nconst layers=',idx=h.lastIndexOf(marker);if(idx<0)throw Error('rc124_main_missing');
   let body=h.slice(idx);
   function one(a,b){if(body.split(a).length!==2)throw Error('rc124_anchor '+a);body=body.replace(a,b);}
   one('registeredBrows=[0,0];','registeredBrows=[0,0],registeredViseme=null,registeredVisemeRenderer=null;');
   one('let image=registeredFace.render(imgs[1],...registeredFaceState);',
     'let image=registeredFace.render(imgs[1],...registeredFaceState);\n  if(registeredViseme!==null){if(!registeredVisemeRenderer)registeredVisemeRenderer=globalThis.ZoeVisemeCandidate.create();image=registeredVisemeRenderer.render(image,registeredViseme);}');
   one('    for (const k of jointKeys) vals[k]=msg.pose[k];',
     '    registeredViseme=validFace(msg.face)&&globalThis.ZoeVisemeCandidate.names.includes(msg.viseme)?msg.viseme:null;\n    if(registeredViseme!==null){registeredFaceState[4]=globalThis.ZoeVisemeCandidate.state(registeredViseme).opening;}\n    for (const k of jointKeys) vals[k]=msg.pose[k];');
   return h.slice(0,idx)+'<script>'+source+'</'+'script>\n'+body;
 }
 return Object.freeze({names,fromPhoneme,state,warp,create,attach});
});
