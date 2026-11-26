const test = require('node:test');
const assert = require('node:assert/strict');
const {Conversation} = require('../zoeos_ui/web/zoespeech-conversation.js');

function fixture() {
  let next = 0, allowed = true, starts = 0, stops = 0;
  const timers = new Map();
  const c = new Conversation({
    canListen: () => allowed, listen: () => { starts++; },
    stop: () => { stops++; }, status: () => {},
    schedule: fn => { timers.set(++next, fn); return next; },
    unschedule: id => timers.delete(id)
  });
  return {c, timers, allow: value => {allowed = value;},
    starts: () => starts, stops: () => stops,
    async flush() { for (const [id, fn] of [...timers]) {timers.delete(id); fn();} await Promise.resolve(); }
  };
}
test('explicit enable and resume only after reply', async () => {
  const f = fixture();
  f.c.enable(); await f.flush(); assert.equal(f.starts(), 1);
  f.c.pauseForReply(); f.c.resume(); await f.flush(); assert.equal(f.starts(), 1);
  f.c.speechPending(); f.c.replyFinished(); await f.flush(); assert.equal(f.starts(), 1);
  f.c.speechFinished(); await f.flush(); assert.equal(f.starts(), 2);
});
test('disable invalidates queued resume', async () => {
  const f = fixture();
  f.c.enable(); f.c.disable(); await f.flush();
  assert.equal(f.starts(), 0); assert.equal(f.stops(), 1);
});
test('busy state blocks scheduled capture, repeated resume deduplicated', async () => {
  const f = fixture();
  f.c.enable(); f.c.resume(); assert.equal(f.timers.size, 1);
  f.allow(false); await f.flush(); assert.equal(f.starts(), 0);
  f.allow(true); f.c.replyFinished(); await f.flush(); assert.equal(f.starts(), 1);
});
test('stop before asynchronous listen dispatch', async () => {
  const f = fixture();
  f.c.enable(); const fn = [...f.timers.values()][0]; fn(); f.c.disable();
  await Promise.resolve(); assert.equal(f.starts(), 0);
});

test('voice confirmation requires explicit final cue and pristine draft', () => {
  const {confirmedTurn} = require('../zoeos_ui/web/zoespeech-conversation.js');
  const valid = {text:'What is the weather, Zoe send.', draft:'What is the weather, Zoe send.',
    complete:true, enabled:true, cleanStart:true, hasAttachments:false};
  assert.equal(confirmedTurn(valid), 'What is the weather');
  for (const override of [{complete:false},{enabled:false},{cleanStart:false},{hasAttachments:true},
    {draft:'edited'},{text:'Zoe send',draft:'Zoe send'},
    {text:'/code test Zoe send',draft:'/code test Zoe send'},
    {text:'Zoe send this later',draft:'Zoe send this later'}]) {
    assert.equal(confirmedTurn({...valid,...override}),null);
  }
});

test('playback completion cannot bypass pending reply', async () => {
  const f = fixture();
  f.c.enable(); await f.flush();
  f.c.pauseForReply(); f.c.speechPending(); f.c.speechFinished();
  await f.flush(); assert.equal(f.starts(),1);
  f.c.replyFinished(); await f.flush(); assert.equal(f.starts(),2);
});
test('new playback invalidates queued microtask before microphone dispatch', async () => {
  const f = fixture(); f.c.enable();
  const fn = [...f.timers.values()][0]; f.timers.clear(); fn();
  f.c.speechPending(); await Promise.resolve(); assert.equal(f.starts(),0);
  f.c.speechFinished(); await f.flush(); assert.equal(f.starts(),1);
});
test('stale timer cannot clear newer resume timer', async () => {
  const f = fixture(); f.c.enable(); const old = [...f.timers.values()][0];
  f.c.speechPending(); f.c.speechFinished(); const current = f.c.timer;
  old(); assert.equal(f.c.timer,current);
  f.c.resume(); assert.equal(f.timers.size,1);
  await f.flush(); assert.equal(f.starts(),1);
});
test('disabled conversation ignores late speech and reply completion', async () => {
  const f = fixture(); f.c.enable(); f.c.pauseForReply(); f.c.speechPending();
  f.c.disable(); f.c.replyFinished(); f.c.speechFinished();
  await f.flush(); assert.equal(f.starts(),0);
});
test('stale microphone rejection cannot disable newer conversation', async () => {
  let reject, attempts=0;
  const timers=new Map(); let next=0;
  const c=new Conversation({canListen:()=>true, listen:()=>{
    attempts++; if(attempts===1)return new Promise((_,r)=>{reject=r;});
  },stop:()=>{},status:()=>{},schedule:fn=>{timers.set(++next,fn);return next;},unschedule:id=>timers.delete(id)});
  async function flush(){for(const [id,fn] of [...timers]){timers.delete(id);fn();} await Promise.resolve();}
  c.enable(); await flush(); c.disable(); c.enable(); await flush();
  reject(Error('old microphone failed')); for(let i=0;i<5;i++)await Promise.resolve();
  assert.equal(c.active,true);assert.equal(attempts,2);
});
