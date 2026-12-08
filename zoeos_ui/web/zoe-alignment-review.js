/* RC126: local review bridge for the PR420 final-audio phoneme contract.
 * Never grants rig activation or claims accuracy. No aligner installation,
 * network requests, inferred phonemes, or fabricated confidence. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.ZoeAlignmentReview=api;})(globalThis,function(){
 'use strict';
 const SCHEMA='zoeos.final-audio-phonemes.v1',hash=/^[a-f0-9]{64}$/;
 const vowels=new Set('AA AE AH AO AW AY EH ER EY IH IY OW OY UH UW'.split(' '));
 const consonants=new Set('B CH D DH F G HH JH K L M N NG P R S SH T TH V W Y Z ZH'.split(' '));
 function phone(v){return typeof v==='string'&&(v==='SIL'||consonants.has(v)||vowels.has(v.replace(/[012]$/,'')));}
 function plan(data,allowUnknownForReview=false){
   if(!data||data.schema!==SCHEMA||data.source!=='external_forced_aligner'||data.phoneme_alignment!==true||data.accuracy_human_reviewed!==false||
      !hash.test(data.audio_sha256)||!hash.test(data.transcript_sha256)||typeof data.audio_sha256!=='string'||typeof data.transcript_sha256!=='string'||
      !data.engine||!['name','version'].every(k=>typeof data.engine[k]==='string'&&/^[ -~]{1,80}$/.test(data.engine[k]))||
      !Number.isFinite(data.duration_seconds)||data.duration_seconds<=0||data.duration_seconds>120||
      !Array.isArray(data.segments)||data.segments.length<1||data.segments.length>12000)throw Error('invalid_final_audio_alignment');
   const cues=[];let last=0,unknown=0,omitted=0,voiced=0;
   for(const s of data.segments){
     if(!s||!phone(s.phoneme)||!Number.isFinite(s.start_seconds)||!Number.isFinite(s.end_seconds)||s.start_seconds<last||
        s.end_seconds<=s.start_seconds||s.end_seconds>data.duration_seconds||
        !(s.confidence===null||(typeof s.confidence==='number'&&Number.isFinite(s.confidence)&&s.confidence>=0&&s.confidence<=1)))throw Error('invalid_alignment_segment');
     last=s.end_seconds;
     if(s.confidence===null)unknown++;
     if(s.confidence===null&&allowUnknownForReview!==true){omitted++;continue;}
     cues.push(Object.freeze({start:s.start_seconds,end:s.end_seconds,phoneme:s.phoneme}));
     if(s.phoneme!=='SIL')voiced++;
   }
   if(!voiced)throw Error('no_reviewable_speech_cues');
   if(cues.length>2000)throw Error('review_cue_limit_exceeded');
   return Object.freeze({clip:Object.freeze({schema:'zoe-speech-visemes-v1',cues:Object.freeze(cues)}),
     unknown,omitted,voiced,duration:data.duration_seconds,reviewOnly:true,rigActivationAllowed:false,timingAccuracyVerified:false});
 }
 async function sha256(bytes){const result=await globalThis.crypto.subtle.digest('SHA-256',bytes);return Array.from(new Uint8Array(result),x=>x.toString(16).padStart(2,'0')).join('');}
 async function prepare(data,audio,transcript,options={}){
   const result=plan(data,options.allowUnknownForReview===true);
   if(!audio||!Number.isFinite(audio.size)||audio.size<=0||audio.size>60000000||typeof audio.arrayBuffer!=='function'||
      typeof transcript!=='string'||!transcript.trim()||transcript.length>4000)throw Error('invalid_review_input');
   const digest=options.digest??sha256;
   // Bind exact file bytes and exact UTF-8 transcript. No trimming or normalisation.
   const [audioHash,textHash]=await Promise.all([audio.arrayBuffer().then(bytes=>digest(bytes)),digest(new TextEncoder().encode(transcript))]);
   if(audioHash!==data.audio_sha256)throw Error('alignment_audio_mismatch');
   if(textHash!==data.transcript_sha256)throw Error('alignment_transcript_mismatch');
   return Object.freeze({...result,hashesMatched:true});
 }
 return Object.freeze({SCHEMA,plan,prepare,sha256});
});
