/* RC96 isolated local PCM playback review; no live rig activation. */
(function(root,factory){
  const api=factory();
  if(typeof module==='object'&&module.exports)module.exports=api;
  else root.ZoeMouthReview=api;
})(typeof globalThis!=='undefined'?globalThis:this,function(){
  'use strict';
  function envelope(buffer){
    if(!(buffer instanceof ArrayBuffer)||buffer.byteLength<44||buffer.byteLength>12000000)throw Error('invalid_wav_size');
    const d=new DataView(buffer),tag=i=>String.fromCharCode(...new Uint8Array(buffer,i,4));
    if(tag(0)!=='RIFF'||tag(8)!=='WAVE'||d.getUint32(4,true)+8!==buffer.byteLength)throw Error('invalid_riff');
    let fmt=null,data=null;
    for(let i=12;i<buffer.byteLength;){
      if(i+8>buffer.byteLength)throw Error('truncated_chunk');
      const id=tag(i),size=d.getUint32(i+4,true),start=i+8,end=start+size;
      if(end+(size%2)>buffer.byteLength)throw Error('truncated_chunk');
      if(id==='fmt '){
        if(fmt||size<16)throw Error('invalid_format');
        fmt={encoding:d.getUint16(start,true),channels:d.getUint16(start+2,true),rate:d.getUint32(start+4,true),byteRate:d.getUint32(start+8,true),align:d.getUint16(start+12,true),bits:d.getUint16(start+14,true)};
      }
      if(id==='data'){if(data)throw Error('duplicate_data');data={start,size};}
      i=end+size%2;
    }
    if(!fmt||!data||fmt.encoding!==1||fmt.bits!==16||![1,2].includes(fmt.channels)||fmt.rate<8000||fmt.rate>48000||fmt.align!==fmt.channels*2||fmt.byteRate!==fmt.rate*fmt.align||data.size%fmt.align)throw Error('unsupported_pcm16');
    const frames=data.size/fmt.align;
    if(frames<=0||frames>fmt.rate*60)throw Error('unsupported_duration');
    const levels=[];
    for(let offset=0;offset<frames;){
      const end=Math.min(frames,Math.floor((levels.length+1)*40*fmt.rate/1000));
      let power=0;
      for(let i=offset*fmt.channels;i<end*fmt.channels;i++){const v=d.getInt16(data.start+i*2,true);power+=v*v;}
      const rms=Math.sqrt(power/((end-offset)*fmt.channels))/32768;
      levels.push(Math.round(Math.min(1,Math.max(0,(rms-.015)/.185))*10000)/10000);
      offset=end;
    }
    return {version:1,kind:'rms_mouth_open',frame_ms:40,duration_ms:Math.round(frames*1000/fmt.rate*1000)/1000,levels};
  }
  function clock(audio,emit,schedule,clear){
    let token=0,timer=null,clip=null,active=false,disposed=false;
    function neutral(){token++;if(timer!==null)clear(timer);timer=null;if(active){active=false;emit(0,false);}}
    function setEnvelope(value){neutral();clip=null;if(disposed)return;
      if(value&&value.version===1&&value.kind==='rms_mouth_open'&&value.frame_ms===40&&Number.isFinite(value.duration_ms)&&value.duration_ms>0&&value.duration_ms<=60000&&Array.isArray(value.levels)&&value.levels.length===Math.ceil(value.duration_ms/40)&&value.levels.every(x=>Number.isFinite(x)&&x>=0&&x<=1))clip={duration:value.duration_ms,levels:value.levels.slice()};
    }
    function playing(){
      if(disposed||active||!clip||!Number.isFinite(audio.duration)||Math.abs(audio.duration*1000-clip.duration)>40)return;
      const run=++token;
      function tick(){
        if(disposed||run!==token)return;
        if(audio.paused||audio.seeking||audio.ended||audio.readyState<3||!Number.isFinite(audio.currentTime)||audio.currentTime<0||audio.currentTime*1000>=clip.duration){neutral();return;}
        const ms=audio.currentTime*1000,p=Math.max(0,Math.min(clip.levels.length-1,ms/40-.5)),l=Math.floor(p),r=Math.min(l+1,clip.levels.length-1),f=p-l;
        const opening=(clip.levels[l]*(1-f)+clip.levels[r]*f)*Math.min(1,(clip.duration-ms)/20);
        active=true;emit(opening,true);
        if(run===token&&!disposed)timer=schedule(tick,33);
      }
      tick();
    }
    const stops=['pause','waiting','seeking','ended','error','emptied'];
    audio.addEventListener('playing',playing);for(const e of stops)audio.addEventListener(e,neutral);
    return {setEnvelope,neutral,dispose(){neutral();disposed=true;clip=null;audio.removeEventListener('playing',playing);for(const e of stops)audio.removeEventListener(e,neutral);}};
  }
  function frameIndex(opening){if(!Number.isFinite(opening)||opening<0||opening>1)throw Error('invalid_opening');return Math.round(opening*20);}
  return {envelope,clock,frameIndex};
});
