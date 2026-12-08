const test=require('node:test');const assert=require('node:assert/strict');
const api=require('../zoeos_ui/web/zoe-v510-primary.js');
function checks(api){
 let t=0,n=0;const check=(v,m)=>{if(!v)throw Error(m);n++};
 const h=api.createHeadRoll(()=>t),step=(time,on=true)=>{t=time;return h.step(on)};
 check(!h.report(3)&&!h.report(NaN)&&!h.report(1,2001),"reject invalid requests");
 check(h.report(2),"report accepted");check(step(0).roll===0,"no initial jump");
 let f=step(50);check(f.roll>0&&f.roll<2&&f.hairLag<0,"smooth rotation and opposing lag");
 for(let i=2;i<20;i++){f=step(i*50);check(f.roll<=2&&f.roll>=0&&Math.abs(f.hairLag)<=2.5,"bounded");}
 const pre=f.roll;f=step(1050);check(f.roll<pre,"lease expiry returns to rest");
 for(let i=22;i<70;i++)f=step(i*50);
 check(f.roll===0&&Math.abs(f.hairLag)<.0001,"rest recovery");
 check(h.report(-2),"negative report");f=step(3500);check(f.roll<0&&f.hairLag>0,"opposite rotation");
 check(step(3550,false).roll===0,"disabled clears");
 check(step(3600).roll===0,"no replay");h.report(2);step(3650);check(step(4000).roll===0,"suspension clears");
 h.report(2);step(4050);check(step(4040).roll===0,"clock rollback clears");
 check(step(NaN).roll===0,"invalid clock");
 const calls=[],ctx={save(){calls.push(['save'])},translate(...a){calls.push(['translate',...a])},rotate(...a){calls.push(['rotate',...a])},restore(){calls.push(['restore'])}};
 api.withHeadRoll(ctx,2,()=>calls.push(['draw']));
 check(calls.map(x=>x[0]).join(',')==='save,translate,rotate,translate,draw,restore',"balanced transform");
 check(calls[1][1]===350&&calls[1][2]===230&&calls[3][1]===-350&&calls[3][2]===-230,"neck pivot fixed");
 check(Math.abs(calls[2][1]-Math.PI/90)<1e-12,"rigid angle no scale");
 calls.length=0;api.withHeadRoll(ctx,0,()=>calls.push(['draw']));check(calls.length===1,"exact rest path");
 calls.length=0;api.withHeadRoll(ctx,999,()=>calls.push(['draw']));check(calls.length===1,"invalid neutral fallback");
 try{api.withHeadRoll(ctx,1,()=>{throw Error('draw')})}catch(_){}check(calls.at(-1)[0]==='restore',"restore on failure");
 return n;
}
test('bounded head roll uses a fixed neck pivot and independent hair lag',()=>assert.equal(checks(api),37));
