const test=require('node:test');const assert=require('node:assert/strict');const api=require('../zoeos_ui/web/zoe-digit-authoring-review.js'),skeleton=require('../zoeos_ui/web/zoe-five-digit-review.js'),region=require('../zoeos_ui/web/zoe-hand-regions-review.js');
function checks(api,skeleton,region){
 let assertions=0,segments=0,poses=0;const check=(v,m)=>{if(!v)throw Error(m);assertions++};
 const L=api.template(skeleton,'L'),R=api.template(skeleton,'R'),spec=skeleton.specification();
 for(let i=0;i<6;i++){const a=L.layers[i],b=R.layers[i];check(a.name===b.name,"same layer");for(let j=0;j<a.joints.length;j++){check(Math.abs(a.joints[j][0]+b.joints[j][0]-160)<1e-9&&a.joints[j][1]===b.joints[j][1],"mirror");check(a.joints[j].every((x,k)=>x>=0&&x<=(k?180:160)),"inside template");if(j){check(Math.abs(Math.hypot(a.joints[j][0]-a.joints[j-1][0],a.joints[j][1]-a.joints[j-1][1])-64*spec[a.name].lengths[j-1])<1e-9,"bone proportions");segments++;}}}
 check(!L.activationAllowed&&!R.activationAllowed,"authoring only");
 for(const name of ['open','point','grasp','pinch'])for(const side of ['L','R']){const p=skeleton.preset(name),a=api.order(skeleton,p,side),b=api.order(skeleton,p,side);check(a[0]==='palm'&&new Set(a).size===6,"complete order");check(JSON.stringify(a)===JSON.stringify(b),"deterministic");poses++;}
 // Synthetic fixture ONLY: deliberately simple capsule masks, not Zoe artwork.
 const manifest={schema:'zoe-hand-digits-v1',side:'L',units:'source-pixels',width:160,height:180,layers:L.layers.map((l,i)=>({name:l.name,parent:l.parent,order:i,joints:l.joints,path:'hands/'+l.name+'.png',sha256:String(i+1).repeat(64)}))};
 const textures=Object.fromEntries(L.layers.map(l=>[l.name,new Uint8ClampedArray(160*180*4)]));
 function fill(name,x,y){textures[name].set([180,140,125,255],(y*160+x)*4);}
 function distSeg(x,y,a,b){const dx=b[0]-a[0],dy=b[1]-a[1],d=dx*dx+dy*dy,t=Math.max(0,Math.min(1,((x-a[0])*dx+(y-a[1])*dy)/d));return Math.hypot(x-a[0]-dx*t,y-a[1]-dy*t);}
 for(let y=0;y<180;y++)for(let x=0;x<160;x++){
   if(x>=46&&x<=114&&y>=16&&y<=86)fill('palm',x,y);
   for(const l of L.layers.slice(1))if(l.joints.slice(1).some((b,i)=>distSeg(x+.5,y+.5,l.joints[i],b)<=l.radius))fill(l.name,x,y);
 }
 const a=api.audit(region,manifest,textures);check(a.passed&&!a.activationAllowed,"synthetic positive fixture "+a.errors.join(','));
 function mutate(name,fn,error){const copy={...textures,[name]:textures[name].slice()};fn(copy[name]);const r=api.audit(region,manifest,copy);check(!r.passed&&!r.activationAllowed&&r.errors.includes(error),"reject "+error+" "+r.errors);}
 mutate('thumb',a=>a.fill(0),'insufficient_palm_overlap:thumb');
 mutate('index',a=>{for(let i=0;i<a.length;i+=4)if(a[i+3])a[i]=0;},'skin_colour_discontinuity:index');
 mutate('middle',a=>{a.set([180,140,125,255],0);},'digit_disconnected:middle');
 mutate('ring',a=>{const p=L.layers.find(x=>x.name==='ring').joints[3];for(let y=0;y<180;y++)for(let x=0;x<160;x++)if(Math.hypot(x+.5-p[0],y+.5-p[1])<5)a.fill(0,(y*160+x)*4,(y*160+x)*4+4);},'uncovered_joint:ring');
 mutate('palm',a=>{for(let y=0;y<27;y++)a.fill(0,y*160*4,(y+1)*160*4);},'wrist_uncovered');
 check(!api.audit(region,manifest,{...textures,little:new Uint8Array(1)}).passed,"invalid dimensions");
 return {assertions,templates:2,segmentsPerHand:segments,orderPoses:poses,syntheticAudit:a.layers,negativeCases:6};
}
test('RC148 authoring geometry and synthetic seam audit',()=>assert.equal(checks(api,skeleton,region).assertions,87));
