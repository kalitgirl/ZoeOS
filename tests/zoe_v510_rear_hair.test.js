const test=require('node:test');const assert=require('node:assert/strict');
const api=require('../zoeos_ui/web/zoe-v510-primary.js');
function checks(api){
 let n=0,t=0;const check=(v,m)=>{if(!v)throw Error(m);n++};
 const hair=api.createRearHairMotion(()=>t),snap=x=>({ready:true,motion:{position:{x}}});
 const step=(time,x,enabled=true,extra={})=>{t=time;return hair.step({...snap(x),...extra},enabled)};
 check(step(0,.3)===0,"first sample");
 let h=0;for(let i=1;i<=20;i++)h=step(i*50,.3+i*.003);
 check(h>0&&h<=3,"right travel");
 for(let i=21;i<=100;i++)h=step(i*50,.36);
 check(Math.abs(h)<1e-6,"settles after stop");
 hair.clear();step(0,.6);for(let i=1;i<=20;i++)h=step(i*50,.6-i*.003);
 check(h<0&&h>=-3,"left travel");
 check(step(1100,.5,false)===0,"off neutral");
 check(step(1150,.4)===0,"enable no impulse");
 check(step(1200,.4,true,{paused:true})===0,"paused neutral");
 check(step(1250,.4)===0,"resume no impulse");
 check(step(1600,.41)===0,"long gap");
 check(step(1650,.9)===0,"teleport");
 check(step(1600,.91)===0,"backward clock");
 check(step(1700,NaN)===0,"invalid position");
 hair.clear();step(0,.3);for(let i=1;i<=100;i++){h=step(i*10,.3+i*.0008);check(Number.isFinite(h)&&Math.abs(h)<=3,"bounded");}
 const calls=[],ctx={drawImage(...x){calls.push(['draw',...x])},save(){calls.push(['save'])},restore(){calls.push(['restore'])},transform(...x){calls.push(['transform',...x])}};
 const l={x:233,y:40,w:234,h:435},im={complete:true,naturalWidth:l.w,naturalHeight:l.h};
 check(!api.drawRearHairLayer(ctx,im,l,0)&&calls.length===0,"exact rest fallback");
 check(!api.drawRearHairLayer(ctx,im,l,4)&&calls.length===0,"invalid angle fallback");
 check(api.drawRearHairLayer(ctx,im,l,3),"draw");
 check(calls[0].slice(2).join(',')==='0,0,234,120,233,40,234,120',"upper pixels untransformed");
 const tr=calls.find(x=>x[0]==='transform');
 check(Math.abs(tr[3]*160+tr[5])<1e-12,"root line fixed");
 check(tr[3]<0,"positive travel hair lags left");
 check(calls[3].slice(2).join(',')==='0,120,234,315,233,160,234,315',"lower source covers remaining rows");
 check(calls.at(-1)[0]==='restore',"context restored");
 check(!api.drawRearHairLayer(ctx,{...im,naturalWidth:12},l,1),"mismatched image");
 return n;
}
test('rear hair responds to movement and preserves its root, source rows and context',()=>assert.equal(checks(api),121));
