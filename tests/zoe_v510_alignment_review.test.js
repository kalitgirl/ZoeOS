const test=require('node:test');const assert=require('node:assert/strict');const api=require('../zoeos_ui/web/zoe-alignment-review.js'),v=require('../zoeos_ui/web/zoe-viseme-candidate.js');const crypto=require('node:crypto');
function checks(api,v){
 let n=0;const check=(x,m)=>{if(!x)throw Error(m);n++};
 const data={schema:api.SCHEMA,source:'external_forced_aligner',audio_sha256:'a'.repeat(64),transcript_sha256:'b'.repeat(64),engine:{name:'MFA',version:'mock'},duration_seconds:1,phoneme_alignment:true,accuracy_human_reviewed:false,segments:[{phoneme:'AA1',start_seconds:.1,end_seconds:.3,confidence:.9},{phoneme:'M',start_seconds:.3,end_seconds:.4,confidence:null},{phoneme:'UW',start_seconds:.5,end_seconds:.7,confidence:.8}]};
 const d=api.plan(data);check(d.unknown===1&&d.omitted===1&&d.clip.cues.length===2,"unknown omitted");
 const c=v.validateClip(d.clip);check(v.sampleClip(c,.35).closed,"unlabelled gap stays neutral");
 const full=api.plan(data,true);check(full.clip.cues.length===3&&full.omitted===0,"explicit review");
 check(v.sampleClip(v.validateClip(full.clip),.35).closed,"MBP closure");
 check(full.reviewOnly&&!full.rigActivationAllowed&&!full.timingAccuracyVerified,"no activation");
 check(Object.isFrozen(full.clip.cues)&&Object.isFrozen(full.clip.cues[0]),"immutable output");
 check(data.segments[1].confidence===null,"no invented confidence");
 const rejects=[{...data,source:'amplitude_heuristic'},{...data,accuracy_human_reviewed:true},{...data,audio_sha256:'bad'},{...data,duration_seconds:121},{...data,segments:[{...data.segments[0],phoneme:'M1'}]},{...data,segments:[{...data.segments[0],confidence:NaN}]},{...data,segments:[{...data.segments[0],confidence:true}]},{...data,segments:[data.segments[0],{...data.segments[1],start_seconds:.2}]},{...data,segments:[{...data.segments[0],end_seconds:2}]},{...data,segments:[{...data.segments[0],confidence:null}]},{...data,segments:[{...data.segments[0],phoneme:'SIL'}]}];
 for(const x of rejects){let err=false;try{api.plan(x)}catch(_){err=true}check(err,"rejected malformed or unreviewable");}
 const onlyUnknown={...data,segments:[{...data.segments[0],confidence:null}]};check(api.plan(onlyUnknown,true).voiced===1,"MFA review explicitly allowed");
 return {n,data};
}
async function digestChecks(api,data){
 let n=0;const check=(x,m)=>{if(!x)throw Error(m);n++};
 const audio={size:4,arrayBuffer:async()=>new Uint8Array([1,2,3,4]).buffer};
 const digest=async x=>new Uint8Array(x instanceof ArrayBuffer?x:x.buffer)[0]===1?'a'.repeat(64):'b'.repeat(64);
 const ok=await api.prepare(data,audio,'Hello',{digest});check(ok.hashesMatched&&ok.reviewOnly,"binding");
 for(const [changed,transcript] of [[{...data,audio_sha256:'c'.repeat(64)},'Hello'],[{...data,transcript_sha256:'c'.repeat(64)},'Hello'],[data,'']]){
   let rejected=false;try{await api.prepare(changed,audio,transcript,{digest})}catch(_){rejected=true}check(rejected,"mismatch rejected");
 }
 return n;
}
test('alignment contract review and unknown confidence',()=>assert.equal(checks(api,v).n,19));
test('hash binding and mismatch contract',async()=>assert.equal(await digestChecks(api,checks(api,v).data),4));
test('actual SHA256 matches final file and UTF-8 transcript',async()=>{const data=checks(api,v).data,bytes=Buffer.from([1,2,3,4]),text='Hello Zoe';data.audio_sha256=crypto.createHash('sha256').update(bytes).digest('hex');data.transcript_sha256=crypto.createHash('sha256').update(text).digest('hex');const digest=async x=>crypto.createHash('sha256').update(Buffer.from(x)).digest('hex');assert.equal((await api.prepare(data,{size:bytes.length,arrayBuffer:async()=>Uint8Array.from(bytes).buffer},text,{digest})).hashesMatched,true);await assert.rejects(api.prepare(data,{size:bytes.length,arrayBuffer:async()=>Uint8Array.from(bytes).buffer},text+' ',{digest}),/transcript_mismatch/);});
