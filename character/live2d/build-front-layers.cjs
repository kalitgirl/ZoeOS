/* Reproducible source-cutout authoring, not a Cubism compiler.
 * Run: node character/live2d/build-front-layers.cjs [playwright module path]
 * Then: python character/live2d/pack-authoring-psd.py
 */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const root = path.resolve(__dirname, '../..');
const target = path.join(root, 'zoeos_ui/assets/live2d/zoe');
const atlasFile = 'zoeos_ui/assets/approved/zoeos-character-full-body-front-black-background.jpg';
const sourceId = 'zoeos-character-full-body-front-black-background';
const sha = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
const W = 450, H = 1024;
const specs = [
  ['Hair_Back_Right','hair.right','Hair_Right',0], ['Hair_Back_Left','hair.left','Hair_Left',10],
  ['Leg_Right_Thigh','leg.right.thigh','Hip_Right',100], ['Leg_Right_Shin','leg.right.shin','Knee_Right',110], ['Leg_Right_Foot','leg.right.foot','Ankle_Right',120],
  ['Leg_Left_Thigh','leg.left.thigh','Hip_Left',130], ['Leg_Left_Shin','leg.left.shin','Knee_Left',140], ['Leg_Left_Foot','leg.left.foot','Ankle_Left',150],
  ['Body_Pelvis','pelvis','Pelvis',200], ['Body_Torso','torso','Chest',210],
  ['Arm_Right_Upper','arm.right.upper','Shoulder_Right',300], ['Arm_Right_Fore','arm.right.fore','Elbow_Right',310], ['Hand_Right','hand.right','Wrist_Right',320],
  ['Arm_Left_Upper','arm.left.upper','Shoulder_Left',330], ['Arm_Left_Fore','arm.left.fore','Elbow_Left',340], ['Hand_Left','hand.left','Wrist_Left',350],
  ['Neck_Accessories','neck','Neck',400], ['Face_Base','face','Head',500],
  ['Eye_Right','eye.right','Eye_Right',600], ['Eye_Left','eye.left','Eye_Left',610],
  ['Brow_Right','brow.right','Brow_Right',620], ['Brow_Left','brow.left','Brow_Left',630], ['Mouth_Base','mouth','Mouth',640],
  ['Hair_Front','hair.front','Hair_Front',700],
];
const deformers = [];
function deformer(id,parent,pivot,type='rotation') {deformers.push({id,name:id,parent,pivot,type});}
deformer('Root',null,[225,992],'warp'); deformer('Pelvis','Root',[225,530],'warp');
deformer('Torso','Pelvis',[225,530]); deformer('Chest','Torso',[225,315],'warp');
deformer('Neck','Chest',[225,237],'warp'); deformer('Head','Neck',[225,212]);
for(const [id,pivot] of [['Hair_Right',[140,160]],['Hair_Left',[295,145]],['Hair_Front',[215,112]],['Eye_Right',[196,137]],['Eye_Left',[256,137]],['Brow_Right',[192,114]],['Brow_Left',[250,113]],['Mouth',[224,177]]]) deformer(id,'Head',pivot,'warp');
for(const side of ['Right','Left']) {
  const left=side==='Left';
  deformer('Shoulder_'+side,'Chest',[left?299:143,254]);
  deformer('Elbow_'+side,'Shoulder_'+side,[left?343:103,425]);
  deformer('Wrist_'+side,'Elbow_'+side,[left?375:64,533]);
  deformer('Hip_'+side,'Pelvis',[left?285:158,535]);
  deformer('Knee_'+side,'Hip_'+side,[left?287:161,705]);
  deformer('Ankle_'+side,'Knee_'+side,[left?292:151,919]);
}
const parameters=[];
const source=(p,s=1,o=0)=>({path:p,scale:s,offset:o});
function parameter(id,name,min,max,defaultValue,target,field,factor,src=null,note=null) {
  const values=[...new Set([min,defaultValue,max])].sort((a,b)=>a-b);
  parameters.push({id,name,min,max,default:defaultValue,step:(max-min)<=2?.01:.1,source:src,
    preview_support:target?'affine_draft':'requires_paint',limitations:note,
    keyforms:values.map(value=>({value,effects:target?[{deformer_id:target,[field]:['scale_x','scale_y'].includes(field)?1+(value-defaultValue)*factor:(value-defaultValue)*factor}]:[]}))});
}
const degrees=180/Math.PI;
parameter('ParamAngleX','Head turn',-12,12,0,'Head','translate_x',.55,null,'Front-only lateral approximation; does not reveal a side view.');
parameter('ParamAngleY','Head pitch',-8,8,0,'Head','translate_y',-.5);
parameter('ParamAngleZ','Head tilt',-8,8,0,'Head','rotation',1,source('pose.headTilt',degrees));
parameter('ParamBodyAngleX','Body twist',-6,6,0,'Torso','translate_x',.7,source('pose.torsoTwist',degrees));
parameter('ParamBodyAngleY','Body pitch',-4,4,0,'Torso','scale_y',-.003);
parameter('ParamBodyAngleZ','Body lean',-5,5,0,'Torso','rotation',1,source('pose.lean',degrees));
parameter('ParamBreath','Breathing',0,1,0,'Chest','scale_x',.006,source('pose.breath',1/.0034));
parameter('ParamZoeBodyBob','Body bob',-1,1,0,'Root','translate_y',-10,source('pose.bob',99.4));
parameter('ParamZoeBodySway','Body sway',-1,1,0,'Root','translate_x',8,source('pose.sway',994/8));
for(const [id,name,min,max,def] of [['ParamEyeLOpen','Left eye open',0,1,1],['ParamEyeROpen','Right eye open',0,1,1],['ParamEyeBallX','Eye aim horizontal',-1,1,0],['ParamEyeBallY','Eye aim vertical',-1,1,0],['ParamMouthOpenY','Mouth open',0,1,0],['ParamMouthForm','Mouth expression',-1,1,0]]) parameter(id,name,min,max,def,null,null,0,null,'Reserved Cubism target. Requires separate lids, sclera, iris or mouth interiors; no fake blink or lip sync is applied.');
for(const side of ['Left','Right']) {
  const s=side==='Left'?'L':'R',field=side.toLowerCase(),sign=s==='L'?-1:1;
  parameter('ParamZoeArm'+s+'Shoulder',side+' shoulder',-10,10,0,'Shoulder_'+side,'rotation',1,source('pose.armSwing',degrees*sign));
  parameter('ParamZoeArm'+s+'Elbow',side+' elbow',0,18,0,'Elbow_'+side,'rotation',sign);
  parameter('ParamZoeHand'+s+'Angle',side+' wrist',-8,8,0,'Wrist_'+side,'rotation',1);
  parameter('ParamZoeLeg'+s+'Hip',side+' hip',-7,7,0,'Hip_'+side,'rotation',1,source('pose.'+field+'.forward',50*sign));
  parameter('ParamZoeLeg'+s+'Knee',side+' knee',0,12,0,'Knee_'+side,'rotation',sign,source('pose.'+field+'.knee',degrees,-.07*degrees));
  parameter('ParamZoeFoot'+s+'Angle',side+' ankle',-7,7,0,'Ankle_'+side,'rotation',1,source('pose.'+field+'.roll',degrees));
  parameter('ParamZoeHair'+s,side+' hair sway',-1,1,0,'Hair_'+side,'rotation',4,source('pose.hairLag',20));
}
parameter('ParamZoeHairFront','Front hair sway',-1,1,0,'Hair_Front','rotation',3,source('pose.hairLag',20));
function mesh([x,y,w,h]) {
  const cols=Math.max(2,Math.min(8,Math.ceil(w/35))),rows=Math.max(2,Math.min(12,Math.ceil(h/40))),vertices=[],triangles=[];
  for(let r=0;r<=rows;r++)for(let c=0;c<=cols;c++)vertices.push([x+w*c/cols,y+h*r/rows]);
  for(let r=0;r<rows;r++)for(let c=0;c<cols;c++){const a=r*(cols+1)+c,b=a+1,d=a+cols+1,e=d+1;triangles.push([a,b,e],[a,e,d]);}
  return {vertices,triangles,method:'regular_grid_draft',status:'requires_contour_refinement'};
}
async function main() {
  const {chromium}=require(process.argv[2]||path.join(root,'tests/browser/node_modules/playwright'));
  const browser=await chromium.launch({headless:true,executablePath:process.env.ZOEOS_AUTHORING_CHROMIUM||undefined,args:['--no-sandbox']});
  try {
    const page=await browser.newPage();
    const bytes=fs.readFileSync(path.join(root,atlasFile));
    const output=await page.evaluate(async ({url,specs,W,H})=>{
      const image=new Image();image.src=url;await image.decode();
      const canvas=document.createElement('canvas');canvas.width=W;canvas.height=H;
      const ctx=canvas.getContext('2d',{willReadFrequently:true});ctx.drawImage(image,215,200,W,H,0,0,W,H);
      const pixels=ctx.getImageData(0,0,W,H),d=pixels.data;
      const arrays=Object.fromEntries(specs.map(([id])=>[id,new Uint8ClampedArray(W*H*4)]));
      const poly=(x,y,points)=>{let inside=false;for(let i=0,j=points.length-1;i<points.length;j=i++){const a=points[i],b=points[j];if((a[1]>y)!==(b[1]>y)&&x<(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0])inside=!inside;}return inside;};
      const features=[
        ['Eye_Left',[[233,123],[254,118],[274,125],[276,143],[258,154],[235,149]]],
        ['Eye_Right',[[176,124],[195,117],[215,124],[216,142],[197,153],[177,147]]],
        ['Brow_Left',[[233,111],[248,104],[267,107],[269,117],[246,116]]],
        ['Brow_Right',[[177,111],[192,105],[210,109],[211,119],[189,118]]],
        ['Mouth_Base',[[205,171],[222,165],[241,171],[239,183],[220,190],[206,183]]],
        ['Face_Base',[[170,91],[199,70],[241,72],[283,95],[289,150],[268,181],[234,204],[206,206],[177,181],[163,145]]],
        ['Neck_Accessories',[[199,199],[243,199],[251,225],[226,237],[196,222]]],
      ];
      function owner(x,y,r,g,b) {
        for(const [id,points] of features)if(poly(x,y,points))return id;
        const pink=r>80&&r>g*1.12&&b>g*1.02;
        if(y<485&&pink){if(y<165)return 'Hair_Front';return x<225?'Hair_Back_Right':'Hair_Back_Left';}
        // Any remaining head silhouette follows the head, never the chest.
        if(y<207)return 'Hair_Front';
        if(y>536&&x<96)return 'Hand_Right';if(y>536&&x>350)return 'Hand_Left';
        if(y>250&&y<560){
          const lx=140-(y-250)*.13,rx=298+(y-250)*.15;
          if(x<lx)return y<426?'Arm_Right_Upper':'Arm_Right_Fore';
          if(x>rx)return y<426?'Arm_Left_Upper':'Arm_Left_Fore';
        }
        if(y>=535&&x>101&&x<335){const side=x<223?'Right':'Left';return 'Leg_'+side+'_'+(y<705?'Thigh':y<919?'Shin':'Foot');}
        if(y>=463&&y<565)return 'Body_Pelvis';
        return 'Body_Torso';
      }
      // Remove only near-black background connected to the canvas boundary.
      // Disconnected dark eye/choker pixels are retained as source artwork.
      const background=new Uint8Array(W*H),queue=new Int32Array(W*H);let end=0;
      function enqueue(p){if(p<0||p>=W*H||background[p])return;const i=p*4;if(Math.max(d[i],d[i+1],d[i+2])>35)return;background[p]=1;queue[end++]=p;}
      for(let x=0;x<W;x++){enqueue(x);enqueue((H-1)*W+x);}for(let y=0;y<H;y++){enqueue(y*W);enqueue(y*W+W-1);}
      for(let cursor=0;cursor<end;cursor++){const p=queue[cursor],x=p%W;if(x>0)enqueue(p-1);if(x<W-1)enqueue(p+1);enqueue(p-W);enqueue(p+W);}
      for(let y=0;y<H;y++)for(let x=0;x<W;x++){
        const i=(y*W+x)*4,r=d[i],g=d[i+1],b=d[i+2];
        d[i+3]=background[y*W+x]?0:255;
        if(!d[i+3]){d[i]=d[i+1]=d[i+2]=0;continue;}
        arrays[owner(x+.5,y+.5,r,g,b)].set(d.subarray(i,i+4),i);
      }
      ctx.putImageData(pixels,0,0);const composite=canvas.toDataURL('image/png').split(',')[1];
      const layers=specs.map(([id])=>{
        const data=arrays[id];let minx=W,miny=H,maxx=-1,maxy=-1;
        for(let y=0;y<H;y++)for(let x=0;x<W;x++)if(data[(y*W+x)*4+3]){minx=Math.min(x,minx);miny=Math.min(y,miny);maxx=Math.max(x,maxx);maxy=Math.max(y,maxy);}
        if(maxx<0)throw new Error('Empty authored part '+id);
        minx=Math.max(0,minx-1);miny=Math.max(0,miny-1);maxx=Math.min(W-1,maxx+1);maxy=Math.min(H-1,maxy+1);
        const w=maxx-minx+1,h=maxy-miny+1,cut=document.createElement('canvas');cut.width=w;cut.height=h;
        const cx=cut.getContext('2d'),im=cx.createImageData(w,h);
        for(let y=0;y<h;y++)im.data.set(data.subarray(((y+miny)*W+minx)*4,((y+miny)*W+minx+w)*4),y*w*4);
        cx.putImageData(im,0,0);return {id,bounds:[minx,miny,w,h],png:cut.toDataURL('image/png').split(',')[1]};
      });
      return {composite,layers};
    },{url:'data:image/jpeg;base64,'+bytes.toString('base64'),specs,W,H});
    fs.mkdirSync(path.join(target,'layers'),{recursive:true});
    const neutral=Buffer.from(output.composite,'base64');fs.writeFileSync(path.join(target,'zoe-front-neutral.png'),neutral);
    const layers=output.layers.map(layer=>{
      const [id,part,deformer_id,draw_order]=specs.find(s=>s[0]===layer.id),png=Buffer.from(layer.png,'base64');
      fs.writeFileSync(path.join(target,'layers',id+'.png'),png);
      const face=/^(Face|Eye|Brow|Mouth)/.test(id),limb=/^(Arm|Hand|Leg)/.test(id);
      return {id,name:id,part,deformer_id,draw_order,url:'/assets/live2d/zoe/layers/'+id+'.png',bounds:layer.bounds,sha256:sha(png),source_asset_ids:[sourceId],reference_asset_ids:['zoeos-reference-live2d-character-sheet'],content_status:'source_cutout',derivation:'exclusive_source_mask',mesh:mesh(layer.bounds),limitations:face?'Source feature cutout. Hidden face paint and independent eyelid/iris/mouth layers remain to be authored.':limb?'Bare body source pixels. Hidden joint overlap remains to be painted; clothing can be authored as separate layers.':'Source cutout. Reveal areas and overlapping hair/accessory paint remain to be authored.'};
    });
    const manifest={schema_version:1,model_id:'zoe-front-layered-draft-v1',name:'Zoe supplied base skin model — layered rig draft',status:'authoring_draft',compiled_model:null,canvas:{width:W,height:H},sources:[{id:sourceId,file:atlasFile,sha256:sha(bytes),crop:[215,200,W,H],status:'owner_approved_source_artwork',background_removal:{method:'boundary_connected_black',max_channel_threshold:35},provenance_file:'zoeos_ui/assets/approved/registry.json'}],artifacts:{composite:{url:'/assets/live2d/zoe/zoe-front-neutral.png',sha256:sha(neutral)}},layers,deformers,parameters,limitations:['Source cutout draft, not a Cubism project or runtime export.','Exclusive masks preserve neutral composition; moving them can reveal unpainted seams.','Facial IDs are reserved and do not animate before subdivision and hidden paint.','Front-only affine preview does not implement full turns, planted-foot IK or wardrobe swapping.']};
    fs.writeFileSync(path.join(target,'authoring.json'),JSON.stringify(manifest,null,2)+'\n');
    console.log(JSON.stringify({layers:layers.length,deformers:deformers.length,parameters:parameters.length,canvas:manifest.canvas,next:'Pack PSD and validate before use'}));
  } finally {await browser.close();}
}
main().catch(error=>{console.error(error.message);process.exitCode=1;});
