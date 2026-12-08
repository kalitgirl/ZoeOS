const test = require('node:test');
const assert = require('node:assert/strict');
const {Wake,isWakePhrase} = require('../zoeos_ui/web/zoespeech-wake.js');
test('wake phrase is standalone, case insensitive and punctuation tolerant',()=>{
  for (const s of ['Hey Zoe','HEY, ZOE!','Hi Zoey.','Hey Zoë']) assert.equal(isWakePhrase(s),true);
  for (const s of ['','Zoe','I said hey Zoe','Hey Zoe send this','Hey Zoe what time is it','Hey Joey',null]) assert.equal(isWakePhrase(s),false);
});
test('one wake stops capture and ignores stale recognition callbacks',async()=>{
  let opts, wakes=0, cancels=0;
  const w=new Wake({start:async o=>{opts=o;return {cancel(){cancels++}}},onWake(){wakes++},onState(){}});
  await w.arm();
  opts.onText('unrelated speech');assert.equal(wakes,0);
  opts.onText('Hey Zoe');opts.onText('Hey Zoe');
  assert.equal(wakes,1);assert.equal(cancels,1);assert.equal(w.active,false);
});
test('stop during startup discards late session',async()=>{
  let resolve, cancels=0,wakes=0;
  const w=new Wake({start:()=>new Promise(r=>resolve=r),onWake(){wakes++},onState(){}});
  const p=w.arm();w.stop();resolve({cancel(){cancels++}});await p;
  assert.equal(cancels,1);assert.equal(wakes,0);assert.equal(w.active,false);
});
test('expired session disarms without automatic restart',async()=>{
  let opts,starts=0;
  const w=new Wake({start:async o=>{opts=o;starts++;return {cancel(){}}},onWake(){assert.fail()},onState(){}});
  await w.arm();opts.onEnd('',{complete:true});assert.equal(w.active,false);assert.equal(starts,1);
});
