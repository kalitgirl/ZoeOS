const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../macOS/ZoeOS/ZoeOS/ZoeRig/Zoe_Rig_v12.93.html'),'utf8');

function harness(source){
 const block=(a,b)=>{const i=source.indexOf(a),j=source.indexOf(b,i);assert.ok(i>=0&&j>i,a);return source.slice(i,j);};
 const helpers=source.split('\n').filter(l=>/^function (attentionClamp|scene960UpperRoll|scene960Stabilise|scene960StableFace|scene960ResetPhysical|scene960HeadOwnership)\(/.test(l)).join('\n');
 const code=helpers+'\n'+block('let spinePhysicalHook=null;','function spineRefresh()')+block('const scene960OldCore=drawCore;','const scene960OldEnable=')+block('const secondary1090Clamp=','const secondary1090OldCore=')+block('const secondary1090OldCore=drawCore;',"for(const id of ['secondary1090On'");
 const setup=`
 let now=0,busy=false,fail=false,behaviourRender=null,spineFrame=null,spineReport=null,spineRoll=0,hands={L:{wrist:0},R:{wrist:0}},face={tilt:0,yaw:0,pitch:0,jaw:0,lb:0,rb:0,lx:0,rx:0},painted=[];
 const clone=v=>JSON.parse(JSON.stringify(v)),clip930Copy=clone;
 const environment={enabled:true,path:[{}],last:0,x:0,y:0};
 const scene960={run:{},last:0,headCorrection:0,face:null,lastFrame:null,status:{moving:true,externalSpeech:true,locks:{L:false,R:false},lanes:{gesture:{active:null},speech:{active:null}}}};
 const vals={sl:0,sr:0,el:0,er:0,kl:0,kr:0},layer940Upper={L:['sl','el'],R:['sr','er']};
 const balance={mode:'idle'},whole={action:null},motion910={rendering:false},calibrate={checked:false},sceneStride={render:null},anchors={};
 const controls=new Map(),uiEl=id=>{if(!controls.has(id))controls.set(id,{checked:!['faceAdvanced','spinePin'].includes(id),textContent:''});return controls.get(id);};
 const performance={now:()=>now},envBusy=()=>busy,surfaceBusy=()=>false,spineBlocked=()=>busy;
 const surfaceVisual=e=>({x:e.x,y:e.y,anchor:350,scale:1});
 const spineRequested=()=>({p:spineRoll}),spineChoose=()=>({f:{pelvis:spineRoll,bend:0,shoulder:0,upper:{a:Math.cos(spineRoll*Math.PI/180),b:Math.sin(spineRoll*Math.PI/180)}},pose:{...vals},feet:{},error:0}),spinePoint=()=>({});
 const scene960Base=()=>({pose:{...vals},hands:clone(hands),face:{...face},motion:{secondary:null}});
 const scene960Evaluate=b=>({...clone(b),pose:{...b.pose,sr:12}});
 const scene960Stop=()=>{scene960.run=null;};
 const applyHandState=h=>{hands=clone(h)},limitAngle=(k,v)=>v;
 let drawCore=()=>{if(fail)throw Error('simulated paint failure');painted.push({face:clone(scene960.face??face),secondary:clone(behaviourRender),pose:{...vals},roll:spineFrame?.pelvis??0});};
 `;
 return new Function(setup+code+`
 return {step(o={}){now+=o.ms??1000/60;environment.last=now;environment.x=o.x??environment.x;environment.y=o.y??environment.y;spineRoll=o.roll??0;Object.assign(face,o.face??{});Object.assign(vals,o.pose??{});busy=!!o.busy;fail=!!o.fail;drawCore();return painted.at(-1);},set:(id,v)=>uiEl(id).checked=v,status:()=>({correction:scene960.headCorrection,head:clone(secondary1090.head),face:scene960.face,hook:spinePhysicalHook,render:behaviourRender,spine:spineFrame,pose:{...vals}})};
 `)();
}
test('six seconds of walking, speech, gaze, blinking and hair pass through the actual nested render wrappers',()=>{
 const h=harness(source);let hairPeak=0,yawPeak=0,pitchPeak=0,rollPeak=0;
 for(let i=0;i<360;i++){const t=i/60,roll=3*Math.sin(t*6),jaw=(1+Math.sin(t*13))*.4,lb=i%60===0?1:0,rb=i%83===0?1:0,kl=20*Math.sin(t*6),yaw=5*Math.sin(t*4),pitch=3*Math.cos(t*5);
 const p=h.step({x:t*50,y:2*Math.sin(t*6),roll,face:{jaw,lb,rb,yaw,pitch,lx:.7,rx:-.3},pose:{kl,kr:-kl}});
 assert.equal(p.face.jaw,jaw);assert.equal(p.face.lb,lb);assert.equal(p.face.rb,rb);assert.equal(p.face.lx,.7);assert.equal(p.face.rx,-.3);assert.equal(p.pose.kl,kl);assert.equal(p.pose.kr,-kl);assert.equal(p.pose.sr,12);
 assert.ok(p.secondary.hairOn);assert.ok(Math.abs(p.secondary.hair)<=5);assert.ok(Math.abs(p.secondary.hairYaw)<=2.5);assert.ok(Math.abs(p.secondary.hairPitch)<=2.5);
 hairPeak=Math.max(hairPeak,Math.abs(p.secondary.hair));yawPeak=Math.max(yawPeak,Math.abs(p.secondary.hairYaw));pitchPeak=Math.max(pitchPeak,Math.abs(p.secondary.hairPitch));rollPeak=Math.max(rollPeak,Math.abs(p.face.tilt));
 const st=h.status();assert.equal(st.hook,null);assert.equal(st.face,null);assert.equal(st.render,null);assert.equal(st.spine,null);assert.equal(st.pose.sr,0);
 }
 for(const peak of [hairPeak,yawPeak,pitchPeak,rollPeak])assert.ok(peak>.05);
});
test('editor interruption resets head physics and resume does not replay old tilt',()=>{
 const h=harness(source);for(let i=0;i<30;i++)h.step({x:i,roll:3,face:{yaw:i/5,jaw:.5}});assert.ok(Math.abs(h.status().correction)>1);
 h.step({busy:true,face:{yaw:-5,jaw:0}});assert.equal(h.status().correction,0);assert.equal(h.status().head.tilt,null);
 const p=h.step({roll:0,face:{yaw:-5,jaw:.4}});assert.equal(p.face.jaw,.4);assert.equal(p.secondary.hairYaw,0);assert.equal(h.status().hook,null);
});
test('render error does not leak temporary face, pose, hair or spine ownership',()=>{
 const h=harness(source);h.step({roll:2});assert.throws(()=>h.step({roll:3,fail:true}));
 const st=h.status();assert.equal(st.face,null);assert.equal(st.render,null);assert.equal(st.spine,null);assert.equal(st.hook,null);assert.equal(st.pose.sr,0);
 const p=h.step({roll:0,face:{jaw:.6}});assert.equal(p.face.jaw,.6);
});
test('manual head editing releases counter-tilt immediately; disabled hair removes automatic lag',()=>{
 const h=harness(source);for(let i=0;i<30;i++)h.step({roll:3,face:{yaw:i/5}});
 h.set('faceAdvanced',true);const a=h.step({roll:3,face:{tilt:2,jaw:.5}});assert.equal(a.face.tilt,2);assert.equal(a.face.jaw,.5);
 h.set('secondary1090Hair',false);const b=h.step({roll:3,face:{yaw:-5}});assert.equal(b.secondary.hairOn,false);assert.equal(h.status().head.tilt,null);
});
