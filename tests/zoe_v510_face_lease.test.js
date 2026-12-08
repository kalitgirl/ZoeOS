const test=require('node:test');const assert=require('node:assert/strict');
const api=require('../zoeos_ui/web/zoe-v510-primary.js');
function leaseChecks(api){
 let n=0,t=100;const check=(x,m)=>{if(!x)throw Error(m);n++};
 const lease=api.createFaceLease(()=>t);
 const b={schema_version:1,preserve_eyelashes:true,preserve_eye_art:true,identity_changed:false,neck_scale:1,attention:{gaze_x:-.5,gaze_y:1},eyes:{left_closure:1,right_closure:.5},speech:{opening:.8}};
 check(!lease.enabled()&&lease.current()===null,"default off");
 check(!lease.publish(b),"off blocks publish");
 check(!lease.enable(1),"strict flag");
 check(lease.enable(true)&&lease.current()===null,"enable empty");
 check(lease.publish(b),"valid publish");
 check(lease.current().join(",")==="-.5,1,1,0.5,0.8".replace("-.5","-0.5"),"all channels");
 b.eyes.left_closure=0;check(lease.current()[2]===1,"source copied");
 const x=lease.current();x[4]=0;check(lease.current()[4]===.8,"output copied");
 lease.enable(true);check(lease.current()[2]===1,"repeated enable idempotent");
 t=1100;check(lease.current()!==null,"1000ms boundary");
 t=1101;check(lease.current()===null,"expires");
 t=100;check(lease.current()===null,"cannot resurrect expired frame");
 lease.publish(b);t=99;check(lease.current()===null,"backward clock");
 t=100;lease.publish(b);lease.clear();check(lease.current()===null&&lease.enabled(),"visibility clear retains opt in");
 lease.publish(b);check(!lease.publish({...b,preserve_eyelashes:false})&&lease.current()===null,"invalid metadata clears");
 lease.publish(b);lease.enable(false);check(lease.current()===null&&!lease.enabled(),"disable clears");
 lease.enable(true);check(lease.current()===null,"reenable cannot replay");
 t=NaN;check(!lease.publish(b),"nonfinite clock");
 t=100;lease.publish(b);lease.dispose();check(!lease.enabled()&&lease.current()===null,"dispose clears");
 check(!lease.enable(true)&&!lease.publish(b),"dispose terminal");
 return n;
}
test('facial lease expires without replay and isolates input and output',()=>assert.equal(leaseChecks(api),20));
