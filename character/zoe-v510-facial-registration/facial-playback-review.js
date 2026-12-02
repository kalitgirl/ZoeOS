/* RC100 independent facial channels and opt-in spontaneous blinking. */
(function(root,factory){
  if(typeof module==='object'&&module.exports)module.exports=factory(require('./audio-mouth-review.js'));
  else root.ZoeFacialReview=factory(root.ZoeMouthReview);
})(typeof globalThis!=='undefined'?globalThis:this,function(mouth){
  'use strict';
  function blinkAt(elapsed){
 if(typeof elapsed!=="number"||!Number.isFinite(elapsed))throw Error("invalid_blink_time");
 const ease=x=>x*x*(3-2*x);
 if(elapsed<=0||elapsed>=275)return 0;
 if(elapsed<100)return ease(elapsed/100);
 if(elapsed<=135)return 1;
 return 1-ease((elapsed-135)/140);
}
  function create(audio,render,{now,requestFrame,cancelFrame,schedule,clear,random=Math.random}){
    let disposed=false;
    const eyes=[0,0],runs=[null,null],tokens=[0,0];
    let opening=0,last=null,automatic=false,autoTimer=null,autoToken=0;
    const autoOwned=[false,false];
    function publish(){
      if(disposed)return;
      const state=[...eyes,opening].map(mouth.frameIndex);
      if(last&&state.every((v,i)=>v===last[i]))return;
      last=state;render(state.slice());
    }
    const clock=mouth.clock(audio,(value,active)=>{opening=active?value:0;publish();},schedule,clear);
    function cancelEye(i){tokens[i]++;if(runs[i]!==null)cancelFrame(runs[i]);runs[i]=null;}
    function validEye(i){if(i!==0&&i!==1)throw Error('invalid_eye');}
    function setEye(i,value){
      validEye(i);mouth.frameIndex(value);if(disposed)return;
      setAuto(false);cancelEye(i);eyes[i]=value;publish();
    }
    function blink(indices){
      validateEyes(indices);if(disposed)return;
      setAuto(false);startBlink(indices,false);
    }
    function validateEyes(indices){
      if(!Array.isArray(indices)||!indices.length||new Set(indices).size!==indices.length)throw Error('invalid_eyes');
      indices.forEach(validEye);
    }
    function startBlink(indices,isAutomatic){
      const start=now();
      for(const i of indices){
        cancelEye(i);autoOwned[i]=isAutomatic;const token=tokens[i];
        // A blink starts from the current manual pose, not an abrupt jump to open.
        const initial=eyes[i];
        function tick(time){
          if(disposed||token!==tokens[i])return;
          runs[i]=null;
          const elapsed=Math.max(0,time-start);
          const amount=blinkAt(elapsed);
          eyes[i]=elapsed<100?initial+(1-initial)*amount:amount;
          publish();
          if(elapsed<275&&token===tokens[i]&&!disposed)runs[i]=requestFrame(tick);
          else if(token===tokens[i])autoOwned[i]=false;
        }
        runs[i]=requestFrame(tick);
      }
    }
    function queueAuto(){
      if(disposed||!automatic)return;
      const value=random(),fraction=Number.isFinite(value)?Math.max(0,Math.min(1,value)):.5;
      const delay=Math.round(2500+3000*fraction),token=++autoToken;
      autoTimer=schedule(()=>{
        if(disposed||!automatic||token!==autoToken)return;
        autoTimer=null;
        // Never override a held manual pose or an ongoing eye animation.
        if(eyes.every(x=>x===0)&&runs.every(x=>x===null))startBlink([0,1],true);
        queueAuto();
      },delay);
    }
    function setAuto(enabled){
      if(typeof enabled!=='boolean')throw Error('invalid_auto');
      if(disposed||automatic===enabled)return;
      automatic=enabled;autoToken++;
      if(autoTimer!==null)clear(autoTimer);
      autoTimer=null;
      if(enabled)queueAuto();
      else {
        for(let i=0;i<2;i++)if(autoOwned[i]){cancelEye(i);autoOwned[i]=false;eyes[i]=0;}
        publish();
      }
    }
    function stopMouth(){clock.neutral();opening=0;publish();}
    function reset(){
      setAuto(false);
      for(let i=0;i<2;i++){cancelEye(i);eyes[i]=0;}
      stopMouth();publish();
    }
    function dispose(){
      if(disposed)return;reset();clock.dispose();disposed=true;
    }
    publish();
    return {setEye,blink,stopMouth,reset,dispose,setAuto,autoEnabled:()=>automatic,
      setEnvelope(value){clock.setEnvelope(value);opening=0;publish();},
      state(){return [...eyes,opening].map(mouth.frameIndex);}
    };
  }
  return {create,blinkAt};
});
