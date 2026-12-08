/* Conservative adaptive sweep for wrist-anchored finger pose transitions. */
(function(root,factory){
  if(typeof module==='object'&&module.exports)module.exports=factory(require('./hand-poses.js'));
  else root.ZoeHandTransition=factory(root.ZoeHandPoses);
})(typeof globalThis!=='undefined'?globalThis:this,function(hands){
  'use strict';
  const finite=Number.isFinite,rad=Math.PI/180;
  const names=['thumb','index','middle','ring','little'];
  const presets={relaxed:[[12,15],[12,20,10],[16,25,14],[20,30,16],[24,35,18]],point:[[25,30],[0,0,0],[60,85,45],[65,90,50],[70,95,55]],open:[[0,0],[0,0,0],[0,0,0],[0,0,0],[0,0,0]],grasp:[[35,50],[55,75,40],[60,80,45],[65,85,50],[70,90,55]]};
  function verify({from='relaxed',to='point',landmarks,wristOrigin,heading=0,side,obstacles=[],padding=0,maxDepth=10}={}){
    if(!hands?.pose||!Object.hasOwn(presets,from)||!Object.hasOwn(presets,to)||!landmarks||!wristOrigin||![wristOrigin.x,wristOrigin.y,heading,padding].every(finite)||padding<0||padding>4096||!['L','R'].includes(side)||!Number.isInteger(maxDepth)||maxDepth<0||maxDepth>12||!Array.isArray(obstacles)||obstacles.length>32)throw new Error('invalid_hand_transition');
    const boxes=obstacles.map(r=>{
      if(!r||![r.left,r.top,r.width,r.height].every(v=>finite(v)&&Math.abs(v)<=100000)||r.width<=0||r.height<=0)throw new Error('invalid_obstacle');
      return [[r.left-padding,r.left+r.width+padding],[r.top-padding,r.top+r.height+padding]];
    });
    let speed=0;
    for(let i=0;i<names.length;i++){
      const a=landmarks[names[i]];
      if(!a||!Array.isArray(a.lengths)||!a.lengths.every(v=>finite(v)&&v>0&&v<=4096))throw new Error('invalid_digit_landmark');
      const delta=presets[to][i].map((v,j)=>Math.abs(v-presets[from][i][j])*rad);
      let accumulated=0;
      for(let j=0;j<a.lengths.length;j++){accumulated+=delta[j];speed+=a.lengths.slice(j).reduce((x,y)=>x+y,0)*delta[j];}
    }
    function geometry(t){
      const p=hands.pose({from,to,progress:t,landmarks,wristOrigin,heading,side});
      return Object.values(p.digits).flatMap(d=>Array.from({length:d.joints.length-1},(_,i)=>[d.joints[i],d.joints[i+1]]));
    }
    function hits(a,b,box,extra){
      let lo=0,hi=1;
      for(const [i,k] of ['x','y'].entries()){
        const d=b[k]-a[k],min=box[i][0]-extra,max=box[i][1]+extra;
        if(d===0){if(a[k]<min||a[k]>max)return false;continue;}
        const t0=(min-a[k])/d,t1=(max-a[k])/d;
        lo=Math.max(lo,Math.min(t0,t1));hi=Math.min(hi,Math.max(t0,t1));if(lo>hi)return false;
      }
      return true;
    }
    const collides=(segments,extra)=>boxes.some(box=>segments.some(([a,b])=>hits(a,b,box,extra)));
    let intervals=0;
    function sweep(lo,hi,depth){
      intervals++;
      const mid=(lo+hi)/2,segments=geometry(mid);
      if(collides(segments,0))return 'collision';
      if(!collides(segments,speed*(hi-lo)/2+1e-9))return 'clear';
      if(depth===maxDepth)return 'uncertain_clearance';
      const left=sweep(lo,mid,depth+1);return left==='clear'?sweep(mid,hi,depth+1):left;
    }
    const reason=collides(geometry(0),0)||collides(geometry(1),0)?'collision':sweep(0,1,0);
    return {status:reason==='clear'?'ready':'blocked',reason,intervals,scope:'hand_digits',executionAuthorized:false,renderedVerified:false};
  }
  return Object.freeze({verify});
});
