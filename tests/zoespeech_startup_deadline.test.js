const test = require('node:test');
const assert = require('node:assert/strict');
const {startupDeadline, Conversation, confirmedTurn} = require('../zoeos_ui/web/zoespeech-conversation.js');

function fixture() {
  const timers = new Map(); let next = 0, expires = 0;
  const controller = new AbortController();
  const schedule = (fn,ms) => {timers.set(++next,{fn,ms});return next;};
  const unschedule = id => timers.delete(id);
  const arm = (ms=8000, cb=()=>{expires++;}) => startupDeadline(controller,cb,ms,schedule,unschedule);
  const fire = () => [...timers.values()][0].fn();
  return {controller,timers,schedule,unschedule,arm,fire,expires:()=>expires};
}
test('deadline invokes invalidation before aborting',()=>{
  const f=fixture();const order=[];f.controller.signal.addEventListener('abort',()=>order.push('abort'));
  f.arm(8000,()=>order.push('invalidate'));f.fire();assert.deepEqual(order,['invalidate','abort']);assert.equal(f.timers.size,0);
});
test('successful startup clears timer without aborting active capture',()=>{
  const f=fixture();const clear=f.arm();const stale=[...f.timers.values()][0].fn;
  assert.equal(clear(),true);assert.equal(clear(),false);stale();assert.equal(f.expires(),0);assert.equal(f.controller.signal.aborted,false);
});
test('external cancellation disarms deadline',()=>{
  const f=fixture();f.arm();const stale=[...f.timers.values()][0].fn;f.controller.abort();stale();assert.equal(f.timers.size,0);assert.equal(f.expires(),0);
});
test('already aborted startup never schedules a timer',()=>{
  const f=fixture();f.controller.abort();assert.equal(f.arm()(),false);assert.equal(f.timers.size,0);
});
test('phase replacement ignores stale health timeout',()=>{
  const f=fixture();const clear=f.arm();const stale=[...f.timers.values()][0].fn;clear();f.arm(30000);stale();assert.equal(f.timers.size,1);assert.equal(f.controller.signal.aborted,false);f.fire();assert.equal(f.expires(),1);
});
test('replayed deadline cannot notify twice',()=>{
  const f=fixture();f.arm();const cb=[...f.timers.values()][0].fn;cb();cb();assert.equal(f.expires(),1);
});
test('abort still happens when timeout callback fails',()=>{
  const f=fixture();f.arm(8000,()=>{throw Error('UI error');});assert.throws(f.fire,/UI error/);assert.equal(f.controller.signal.aborted,true);
});
test('invalid timeout rejected without scheduling',()=>{
  const f=fixture();for(const ms of [0,-1,NaN,Infinity,1.2,60001,'8000']) assert.throws(()=>f.arm(ms),/invalid_startup_deadline/);assert.equal(f.timers.size,0);
});
test('timeout disables conversation before cancelling startup',()=>{
  const f=fixture();let stopped=0;const c=new Conversation({canListen:()=>false,listen:()=>{},stop:()=>{stopped++;f.controller.abort();},status:()=>{}});c.enable();f.arm(8000,()=>c.disable('timeout'));f.fire();assert.equal(c.active,false);assert.equal(stopped,1);assert.equal(f.controller.signal.aborted,true);
});
test('incomplete timed-out transcription remains ineligible for voice send',()=>{
  const text='hello Zoe send';assert.equal(confirmedTurn({text,draft:text,complete:false,enabled:true,cleanStart:true,hasAttachments:false}),null);
});
