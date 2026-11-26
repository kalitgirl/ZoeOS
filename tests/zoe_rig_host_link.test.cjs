const test = require('node:test');
const assert = require('node:assert/strict');
const {create} = require('../macOS/ZoeOS/ZoeOS/zoe-rig-host-link.js');
function harness() {
  let state={active:false,session:0,lastSequence:-1}, sent=[], contexts=[], stops=0;
  const engine={status:()=>({...state}),start(){state={active:true,session:state.session+1,lastSequence:-1};return this.status();},
    stop(){stops++;state.active=false;},dispatch(e){assert.equal(e.session,state.session);assert.equal(e.sequence,state.lastSequence+1);state.lastSequence=e.sequence;sent.push(e);}};
  return {engine,state:()=>state,sent,contexts,stops:()=>stops,link:create(engine,{setContext:c=>contexts.push(c)})};
}
const packet={ready:true,context:'listening',mood:'curious',gesture:'wave'};
test('mirrors bounded activity and deduplicates repeated samples',()=>{
  const h=harness();h.link.begin();assert.equal(h.link.apply(packet),true);h.link.apply(packet);
  assert.deepEqual(h.contexts,['listening']);assert.deepEqual(h.sent.map(e=>e.type),['emotion','gesture']);
  h.link.apply({...packet,context:'speaking',mood:'excited',gesture:'point'});
  assert.deepEqual(h.contexts,['listening','speaking']);assert.equal(h.sent.at(-1).kind,'point');
});
test('never takes over manually started engine',()=>{
  const h=harness();h.engine.start();assert.equal(h.link.apply(packet),false);h.link.stop();assert.equal(h.stops(),0);
});
test('manual stop blocks reacquisition until explicit relink',()=>{
  const h=harness();h.link.apply(packet);h.engine.stop();assert.equal(h.link.apply(packet),false);assert.equal(h.link.apply(packet),false);
  h.link.begin();assert.equal(h.link.apply(packet),true);
});
test('pause and reduced motion stop only owned session',()=>{
  const h=harness();h.link.apply(packet);h.link.apply({...packet,reducedMotion:true});assert.equal(h.stops(),1);
  h.link.apply({...packet,paused:true});assert.equal(h.stops(),1);
});
test('unknown values are not passed as engine commands',()=>{
  const h=harness();assert.equal(h.link.apply({...packet,context:'unknown'}),false);
  h.link.apply({...packet,mood:'unknown',gesture:'unknown'});assert.equal(h.sent.length,1);assert.equal(h.sent[0].name,'neutral');
});
