/* Local keyword frames. No cloud requests, recording files, or speech text. */
(function(root) {
  'use strict';
  const RATE=16000, FRAME=1280, BATCH=FRAME*4;
  class Encoder {
    constructor(rate, emit) {
      if (!Number.isFinite(rate)||rate<RATE||rate>192000) throw Error('invalid_rate');
      this.ratio=rate/RATE; this.left=this.ratio; this.sum=0; this.used=0;
      this.buffer=new ArrayBuffer(BATCH*2);this.view=new DataView(this.buffer);this.emit=emit;
    }
    push(samples) {
      for (const raw of samples) {
        const x=Number.isFinite(raw)?Math.max(-1,Math.min(1,raw)):0;
        let remaining=1;
        while(remaining>1e-9) {
          const take=Math.min(remaining,this.left);
          this.sum+=x*take;this.left-=take;remaining-=take;
          if(this.left<1e-9) {
            const v=this.sum/this.ratio;
            this.view.setInt16(this.used++*2,Math.round(v*(v<0?32768:32767)),true);
            this.left=this.ratio;this.sum=0;
            if(this.used===BATCH) {
              const packet=this.buffer;
              this.buffer=new ArrayBuffer(BATCH*2);this.view=new DataView(this.buffer);this.used=0;
              this.emit(packet);
            }
          }
        }
      }
    }
  }
  async function start({signal,onText,onEnd}) {
    const Audio=root.AudioContext||root.webkitAudioContext;
    if(!Audio||!root.AudioWorkletNode||!navigator.mediaDevices?.getUserMedia) throw Error('wake_capture_unavailable');
    let ctx,stream,source,node,mute,id,timer,ended=false,busy=false,seq=0,queue=[];
    const controller=new AbortController();
    function release() {
      clearTimeout(timer);
      if(stream)stream.getTracks().forEach(t=>t.stop());
      if(node){node.port.onmessage=null;node.disconnect();}
      if(source)source.disconnect();
      if(mute)mute.disconnect();
      if(ctx&&ctx.state!=='closed')ctx.close().catch(()=>{});
    }
    function remoteCancel() {
      if(id)fetch('/api/voice/wake/cancel',{method:'POST',credentials:'same-origin',keepalive:true,
        headers:{'X-ZoeSpeech-Wake':id}}).catch(()=>{});
    }
    function finish(complete=false) {
      if(ended)return;
      ended=true;controller.abort();signal?.removeEventListener('abort',cancel);
      queue=[];release();remoteCancel();onEnd('',{complete});
    }
    function cancel(){finish(false);}
    function check(){if(ended||signal?.aborted)throw Error('cancelled');}
    async function request(action,body) {
      const headers={};
      if(id)headers['X-ZoeSpeech-Wake']=id;
      if(body){headers['Content-Type']='application/octet-stream';headers['X-ZoeSpeech-Sequence']=String(seq);}
      const abort=new AbortController(), stop=()=>abort.abort();
      controller.signal.addEventListener('abort',stop,{once:true});
      if(controller.signal.aborted)stop();
      const deadline=setTimeout(stop,15000);
      try {
        const response=await fetch('/api/voice/wake/'+action,{method:'POST',credentials:'same-origin',headers,body,signal:abort.signal});
        const result=await response.json();
        if(!response.ok||!result.ok)throw Error(result.error||'wake_request_failed');
        return result;
      }finally{clearTimeout(deadline);controller.signal.removeEventListener('abort',stop);}
    }
    async function pump() {
      if(busy||ended)return;
      busy=true;
      try{
        while(queue.length&&!ended){
          const result=await request('append',queue.shift());
          if(ended)return;
          if(result.next_sequence!==++seq)throw Error('wake_sequence_mismatch');
          if(typeof result.wake!=='boolean')throw Error('wake_contract');
          if(result.wake===true){onText('Hey Zoe');finish(true);return;}
        }
      }catch(_){if(!ended)finish(false);}
      finally{busy=false;if(queue.length&&!ended)pump();}
    }
    try{
      check();signal?.addEventListener('abort',cancel,{once:true});
      ctx=new Audio();await ctx.resume();check();
      stream=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true}});
      check();await ctx.audioWorklet.addModule('/web/zoespeech-capture.js');check();
      const first=await request('start');id=first.session_id;
      if(ended){remoteCancel();throw Error('cancelled');}
      if(typeof id!=='string'||!id||first.rate!==RATE||first.frame!==FRAME)throw Error('wake_contract');
      const encoder=new Encoder(ctx.sampleRate,packet=>{
        if(ended)return;
        if(queue.length>=4){finish(false);return;}
        queue.push(packet);pump();
      });
      source=ctx.createMediaStreamSource(stream);node=new AudioWorkletNode(ctx,'zoespeech-capture');
      mute=ctx.createGain();mute.gain.value=0;
      node.port.onmessage=e=>{if(!ended&&e.data.samples)encoder.push(e.data.samples);};
      node.onprocessorerror=()=>finish(false);
      stream.getTracks().forEach(t=>t.addEventListener('ended',()=>finish(false)));
      source.connect(node);node.connect(mute);mute.connect(ctx.destination);
      timer=setTimeout(()=>finish(true),300000);
      return {cancel};
    }catch(error){ended=true;controller.abort();queue=[];release();remoteCancel();signal?.removeEventListener('abort',cancel);throw error;}
  }
  const api={Encoder,start};
  if(typeof module!=='undefined'&&module.exports)module.exports=api;
  else root.ZoeSpeechKeyword=api;
})(typeof window!=='undefined'?window:globalThis);
