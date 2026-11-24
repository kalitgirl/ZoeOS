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
  f.c.speechPending(); f.c.replyFinished(); await f.flush(); assert.equal(f.starts(), 2);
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
