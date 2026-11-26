const test = require('node:test');
const assert = require('node:assert/strict');
const {Transcript} = require('../zoeos_ui/web/zoespeech-transcript.js');
const add = (t,text,seq,draft=t.draft) => t.append(text,{sequence:seq},draft);
const complete = {complete:true};

test('joins contiguous windows without removing intentional repetition',()=>{
  const t=new Transcript(); add(t,'I really',0); add(t,'really like this',1); add(t,'Zoe send',2);
  assert.equal(t.text,'I really really like this Zoe send');
  assert.equal(t.finish(complete,t.draft).voiceConfirm,true);
});
test('exact callback replay is ignored but distinct repeated windows remain',()=>{
  const t=new Transcript(); add(t,'yes',0); add(t,'yes',0); add(t,'yes',1);
  assert.equal(t.text,'yes yes'); assert.equal(t.review,false);
});
test('conflicting callback replay requires manual review',()=>{
  const t=new Transcript(); add(t,'original',0); add(t,'different',0); add(t,'Zoe send',1);
  assert.equal(t.text,'original Zoe send'); assert.equal(t.finish(complete,t.draft).voiceConfirm,false);
});
test('missing and out of order windows cannot authorise voice confirmation',()=>{
  const t=new Transcript(); add(t,'start',0); add(t,'Zoe send',2); add(t,'late',1);
  assert.equal(t.text,'start Zoe send'); assert.equal(t.finish(complete,t.draft).voiceConfirm,false);
});
test('empty recognised audio window makes the turn review-only',()=>{
  const t=new Transcript(); add(t,'question',0); add(t,'   ',1); add(t,'Zoe send',2);
  assert.equal(t.next,3); assert.equal(t.finish(complete,t.draft).voiceConfirm,false);
});
test('a cue assembled across audio windows is not a confirmation',()=>{
  const t=new Transcript(); add(t,'question Zoe',0); add(t,'send',1);
  assert.equal(t.finish(complete,t.draft).trusted,true); assert.equal(t.finish(complete,t.draft).voiceConfirm,false);
});
test('user edits and pre-existing drafts are preserved but never auto-submitted',()=>{
  const t=new Transcript('typed'); add(t,'speech',0); add(t,'Zoe send',1,'edited');
  assert.equal(t.draft,'edited Zoe send'); assert.equal(t.finish(complete,t.draft).voiceConfirm,false);
  const u=new Transcript(); add(u,'question Zoe send',0);
  assert.equal(u.finish(complete,'changed').voiceConfirm,false);
});
test('incomplete recognition never confirms even with terminal cue',()=>{
  const t=new Transcript(); add(t,'question Zoe send',0);
  assert.equal(t.finish({complete:false},t.draft).voiceConfirm,false);
});
test('bounded draft and invalid sequence values fail closed',()=>{
  const t=new Transcript(); add(t,'a'.repeat(3999),0); add(t,'Zoe send',1);
  assert.equal(t.draft.length,3999); assert.equal(t.review,true);
  const u=new Transcript(); add(u,'bad',256); add(u,'bad',-1); add(u,'bad',undefined);
  assert.equal(u.text,''); assert.equal(u.review,true);
});
test('cloud final is accepted as one segment, no cross-window deduplication',()=>{
  const t=new Transcript(); add(t,'Please, please help Zoe send.',0);
  assert.equal(t.text,'Please, please help Zoe send.'); assert.equal(t.finish(complete,t.draft).voiceConfirm,true);
});
