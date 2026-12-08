const test=require('node:test');const assert=require('node:assert/strict');
const api=require('../zoeos_ui/web/zoe-head-axes-candidate.js');
function checks(api){
 let n=0,t=0;const check=(v,m)=>{if(!v)throw Error(m);n++};
 for(const r of [-2,-1,0,1,2])for(const y of [-12,-6,0,6,12])for(const p of [-8,-4,0,4,8]){
  const [a,b,c,d,e,f]=api.matrix(r,y,p);check(Math.abs(a*350+c*214+e-350)<1e-9&&Math.abs(b*350+d*214+f-214)<1e-9,"pivot");check(a*d-b*c>.96,"det");
 }
 for(const lag of [[0,0,0],[2.5,2.5,2.5],[-2.5,-2.5,-2.5],[0,2.5,-2.5]])for(const w of [.55,1]){
  const [a,b,c,d,e,f]=api.hairMatrix(lag,w);check(Math.abs(c*160+e)<1e-10&&Math.abs(d*160+f-160)<1e-10,"root line");check(a*d-b*c>=.98-1e-12,"hair orientation");
 }
 const ctrl=api.create(()=>t),at=(ms,target,enabled=true)=>{t=ms;return ctrl.step(target,enabled)};
 at(0,[0,0,0]);let f=at(80,[0,12,0]);check(f.axes[1]>0&&f.lag[1]<0&&f.lag[0]===0&&f.lag[2]===0,"yaw lag independent");
 ctrl.reset();at(0,[0,0,0]);f=at(80,[0,0,-8]);check(f.lag[2]>0&&f.lag[1]===0,"pitch lag independent");
 for(let i=2;i<80;i++){f=at(i*80,[2,12,-8]);check(api.validAxes(f.axes)&&api.validLag(f.lag),"bounded");}
 check(f.lag.every(x=>Math.abs(x)<1e-6),"settled");
 check(at(6400,[2,12,-8],false).axes.every(x=>x===0),"disable");
 check(at(6480,[2,12,-8]).axes.every(x=>x===0),"resume no impulse");
 check(at(6900,[2,12,-8]).axes.every(x=>x===0),"suspend");
 check(at(6980,[3,0,0]).axes.every(x=>x===0),"invalid input");
 check(!api.validAxes(Array(3))&&!api.validLag([0,NaN,0]),"strict arrays");
 const log=[],ctx={save(){log.push("save")},transform(){log.push("matrix")},restore(){log.push("restore")}};
 api.withAxes(ctx,[2,12,8],()=>log.push("draw"));check(log.join(",")==="save,matrix,draw,restore","scope");
 log.length=0;api.withAxes(ctx,[0,0,0],()=>log.push("draw"));check(log.join(",")==="draw","rest exact");
 try{api.withAxes(ctx,[1,1,1],()=>{throw Error("test")})}catch(_){}check(log.at(-1)==="restore","restore failure");
 return n;
}
test('RC118 attachment, independent lag and recovery',()=>assert.equal(checks(api),355));
