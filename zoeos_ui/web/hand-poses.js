/* Authored flexion presets. Requires registered palm-local digit landmarks. */
(function(root,factory){
  if(typeof module==='object'&&module.exports)module.exports=factory(require('./hand-articulation.js'));
  else root.ZoeHandPoses=factory(root.ZoeHandArticulation);
})(typeof globalThis!=='undefined'?globalThis:this,function(art){
  'use strict';
  const names=['thumb','index','middle','ring','little'];
  const presets={relaxed:[[12,15],[12,20,10],[16,25,14],[20,30,16],[24,35,18]],point:[[25,30],[0,0,0],[60,85,45],[65,90,50],[70,95,55]],open:[[0,0],[0,0,0],[0,0,0],[0,0,0],[0,0,0]],grasp:[[35,50],[55,75,40],[60,80,45],[65,85,50],[70,90,55]]};
  function pose({from='relaxed',to='relaxed',progress=1,landmarks,wristOrigin,heading=0,side}={}){
    if(!art?.digit||!Object.hasOwn(presets,from)||!Object.hasOwn(presets,to)||!Number.isFinite(progress)||progress<0||progress>1||!['L','R'].includes(side)||!wristOrigin||![wristOrigin.x,wristOrigin.y,heading].every(Number.isFinite)||!landmarks)throw new Error('invalid_hand_pose');
    const mirror=side==='L'?-1:1,c=Math.cos(heading),s=Math.sin(heading);
    const transform=p=>({x:wristOrigin.x+p.x*c-mirror*p.y*s,y:wristOrigin.y+p.x*s+mirror*p.y*c});
    const t=progress*progress*(3-2*progress),digits={};
    for(const [i,name] of names.entries()){
      const a=landmarks[name];
      if(!a?.base||![a.base.x,a.base.y,a.heading].every(Number.isFinite)||!Array.isArray(a.lengths)||!a.lengths.every(Number.isFinite))throw new Error('missing_digit_landmark');
      const flexion=presets[from][i].map((v,j)=>v+(presets[to][i][j]-v)*t);
      const local=art.digit({base:a.base,lengths:a.lengths,heading:a.heading,flexion,thumb:i===0});
      const joints=local.joints.map(transform);
      digits[name]={joints,tip:joints[joints.length-1],flexion};
    }
    return {digits,indexTip:digits.index.tip,liveVerified:false,exactContactVerified:false};
  }
  return Object.freeze({pose});
});
