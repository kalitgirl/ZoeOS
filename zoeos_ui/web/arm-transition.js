/* Conservative continuous sweep of a fixed-shoulder two-bone arm. */
(function(root,factory){
  if(typeof module==='object'&&module.exports)module.exports=factory();
  else root.ZoeArmTransition=factory();
})(typeof globalThis!=='undefined'?globalThis:this,function(){
  'use strict';
  const finite=Number.isFinite, rad=Math.PI/180;
  function verify({shoulder,upper,forearm,start,end,obstacles=[],padding=0,maxDepth=10}={}){
    const valid=p=>p&&finite(p.shoulder)&&finite(p.elbow)&&Math.abs(p.shoulder)<=180&&Math.abs(p.elbow)<=150;
    if(!shoulder||![shoulder.x,shoulder.y].every(v=>finite(v)&&Math.abs(v)<=100000)||![upper,forearm].every(v=>finite(v)&&v>0&&v<=4096)||!valid(start)||!valid(end)||!finite(padding)||padding<0||padding>4096||!Number.isInteger(maxDepth)||maxDepth<0||maxDepth>12||!Array.isArray(obstacles)||obstacles.length>32)throw new Error('invalid_transition');
    const boxes=obstacles.map(r=>{
      if(!r||![r.left,r.top,r.width,r.height].every(v=>finite(v)&&Math.abs(v)<=100000)||r.width<=0||r.height<=0)throw new Error('invalid_obstacle');
      return [[r.left-padding,r.left+r.width+padding],[r.top-padding,r.top+r.height+padding]];
    });
    const da=(end.shoulder-start.shoulder)*rad,db=(end.elbow-start.elbow)*rad;
    // Upper bounds on joint speed per unit of normalised transition time.
    const speed=upper*Math.abs(da)+forearm*Math.abs(da+db);
    function pose(t){
      const a=start.shoulder*rad+da*t,b=start.elbow*rad+db*t;
      const elbow={x:shoulder.x+upper*Math.cos(a),y:shoulder.y+upper*Math.sin(a)};
      return [shoulder,elbow,{x:elbow.x+forearm*Math.cos(a+b),y:elbow.y+forearm*Math.sin(a+b)}];
    }
    function hits(a,b,box,extra){
      let lo=0,hi=1;
      for(const [i,k] of ['x','y'].entries()){
        const delta=b[k]-a[k],min=box[i][0]-extra,max=box[i][1]+extra;
        if(delta===0){if(a[k]<min||a[k]>max)return false;continue;}
        const t0=(min-a[k])/delta,t1=(max-a[k])/delta;
        lo=Math.max(lo,Math.min(t0,t1));hi=Math.min(hi,Math.max(t0,t1));if(lo>hi)return false;
      }
      return true;
    }
    const intersects=(p,extra)=>boxes.some(b=>hits(p[0],p[1],b,extra)||hits(p[1],p[2],b,extra));
    let intervals=0;
    function check(lo,hi,depth){
      intervals++;
      const mid=(lo+hi)/2,p=pose(mid);
      if(intersects(p,0))return 'collision';
      if(!intersects(p,speed*(hi-lo)/2+1e-9))return 'clear';
      if(depth===maxDepth)return 'uncertain_clearance';
      const left=check(lo,mid,depth+1);return left==='clear'?check(mid,hi,depth+1):left;
    }
    const reason=intersects(pose(0),0)||intersects(pose(1),0)?'collision':check(0,1,0);
    return {status:reason==='clear'?'ready':'blocked',reason,intervals,scope:'arm_only',executionAuthorized:false,renderedVerified:false};
  }
  return Object.freeze({verify});
});
