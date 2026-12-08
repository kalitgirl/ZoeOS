const test=require('node:test');const assert=require('node:assert/strict');const api=require('../zoeos_ui/web/zoe-viseme-candidate.js');
function checks(api){
 let n=0;const check=(v,m)=>{if(!v)throw Error(m);n++};
 const data={schema:'zoe-speech-visemes-v1',cues:[{start:0,end:.2,phoneme:'AA1'},{start:.2,end:.28,phoneme:'M'},{start:.28,end:.5,viseme:'O'},{start:.6,end:.8,viseme:'I'}]};
 const clip=api.validateClip(data),s=t=>api.sampleClip(clip,t);
 check(s(.1).opening===.9,"vowel");
 for(let i=0;i<80;i++){const f=s(.2+i*.001);check(f.closed&&f.opening===0,"full consonant closure");}
 check(s(.199999).opening<.00001&&s(.280001).opening<.00001,"smooth consonant boundary");
 check(s(.27).closed&&s(.55).closed&&s(.8).closed&&s(-1).closed,"silence");
 check(s(.35).round>.7,"rounded vowel");check(s(.7).spread>.8,"spread");
 const contiguous=api.validateClip({schema:data.schema,cues:[{start:0,end:.2,viseme:'A'},{start:.2,end:.4,viseme:'O'}]});
 check(Math.abs(api.sampleClip(contiguous,.199999).opening-api.sampleClip(contiguous,.2).opening)<1e-6,"adjacent continuity");
 for(const bad of [null,{schema:data.schema,cues:[]},{schema:data.schema,cues:[{start:0,end:1,viseme:'A'},{start:.5,end:2,viseme:'O'}]},{schema:data.schema,cues:[{start:0,end:1,viseme:'A',phoneme:'M'}]},{schema:data.schema,cues:[{start:0,end:601,viseme:'A'}]}]){let failed=false;try{api.validateClip(bad)}catch(_){failed=true}check(failed,"reject malformed");}
 const media={paused:false,ended:false,seeking:false,readyState:4,duration:1,currentTime:.1},sampler=api.createMediaSampler(),rev=sampler.bind(media,data);
 check(sampler.sample(rev).opening===.9,"media clock");
 media.currentTime=.24;check(sampler.sample(rev).closed,"media closure");
 media.currentTime=.35;media.paused=true;check(sampler.sample(rev).closed,"pause");
 media.paused=false;media.seeking=true;check(sampler.sample(rev).closed,"seek");
 media.seeking=false;check(sampler.sample(rev).round>.7,"seek recovery");
 media.readyState=1;check(sampler.sample(rev).closed,"buffering");
 media.readyState=4;media.duration=.4;check(sampler.sample(rev).closed,"short clip");
 media.duration=1;sampler.clear();check(sampler.sample(rev).closed,"cancel");
 const next=sampler.bind(media,data);check(next!==rev&&sampler.sample(rev).closed,"stale revision");
 check(sampler.sample(next).round>.7,"replacement");
 const a=new Uint8ClampedArray(136*147*4).fill(20),b=new Uint8ClampedArray(a.length).fill(100),mixed=api.blendFrames(a,b,.5);
 check(mixed[0]===20&&mixed[(124*136+68)*4]===60&&mixed.at(-1)===20,"mouth-only interpolation");
 check(!api.validSample({opening:1,closed:true,spread:0,round:0,upperLip:0,lowerLip:0}),"invalid closed state");
 return n;
}
test('timed cue closure, media clock and cancellation',()=>assert.equal(checks(api),103));
