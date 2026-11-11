"""Isolated qualification candidate: real MOC3 export of existing affine source-cutout draft.
No paint, alpha, likeness or source PNG changes. Not production artwork/rig.
MIT writer remains external; no implementation copied into ZoeOS.
"""
import sys,json,itertools,math,shutil,hashlib,argparse
from pathlib import Path
import numpy as np
base=Path(__file__).resolve().parent
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--repo',type=Path,default=Path('/workspace/ZoeOS'))
parser.add_argument('--writer',type=Path,default=base/'moc3-writer')
parser.add_argument('--out',type=Path,default=base/'zoe-draft-candidate')
args=parser.parse_args()
repo=args.repo.resolve()
sys.path.insert(0,str(args.writer.resolve()/'src'))
from autorig.build import RigBuilder,ArtMeshSpec
from autorig.mesh import Mesh
authoring=repo/'zoeos_ui/assets/live2d/zoe/authoring.json'
j=json.loads(authoring.read_text())
w,h=j['canvas']['width'],j['canvas']['height'];ppu=w
out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
r=RigBuilder(w,h,ppu)
r.canvas.origin_x=w/2;r.canvas.origin_y=h/2;r.canvas.canvas_width=w;r.canvas.canvas_height=h;r.canvas.canvas_flag=0
for p in j['parameters']:r.add_param(p['id'],p['min'],p['max'],p['default'],[k['value'] for k in p['keyforms']])
didx={d['id']:i for i,d in enumerate(j['deformers'])}
textures=[];checks=[]
for i,l in enumerate(j['layers']):
 pi=r.add_part(l['part']+'__'+l['id'])
 v=np.array(l['mesh']['vertices'],dtype=np.float32)
 # MOC3 canvas_flag=0 stores source coordinates with Y down. Core flips
 # both model Y and texture V when loading; raw V must therefore be top=0.
 x,y,lw,lh=l['bounds'];uv=np.stack(((v[:,0]-x)/lw,(v[:,1]-y)/lh),axis=1)
 v=np.stack((v[:,0]/w,v[:,1]/h),axis=1)
 mesh=Mesh(v,uv,np.array(l['mesh']['triangles'],dtype=np.uint16).reshape(-1))
 r.add_mesh(ArtMeshSpec(l['id'],mesh,pi,texture_no=i,draw_order=l['draw_order'],parent_deformer=didx[l['deformer_id']]))
 rel='textures/'+l['id']+'.png';dest=out/rel;dest.parent.mkdir(exist_ok=True)
 source=repo/l['url'].lstrip('/')
 if not source.exists(): source=repo/'zoeos_ui'/l['url'].lstrip('/')
 shutil.copyfile(source,dest)
 sha=hashlib.sha256(dest.read_bytes()).hexdigest();assert sha==l['sha256']
 textures.append(rel);checks.append({'id':l['id'],'sha256':sha,'source':source.relative_to(repo).as_posix(),'texture':rel})
m=r.build();S=m.sections
localparams=[];bindings=[()];binding_index={():0};b_off=[0];b_len=[0];b_kti=[]
warp_off=[];warp_len=[];warp_binding=[];key_off=[];key_opacity=[]
positions=list(S['key_pos_src.xy'])
DEFAULT={'rotation':0,'translate_x':0,'translate_y':0,'scale_x':1,'scale_y':1,'opacity':1}
grid=np.array([[0,0],[w,0],[0,h],[w,h]],dtype=np.float64)
for di,d in enumerate(j['deformers']):
 ps=[i for i,p in enumerate(j['parameters']) if p['preview_support']=='affine_draft' and any(e['deformer_id']==d['id'] for k in p['keyforms'] for e in k['effects'])]
 key=tuple(ps)
 if key not in binding_index:
  binding_index[key]=len(bindings);bindings.append(key);b_off.append(len(b_kti));b_len.append(len(key));b_kti.extend(key)
 bi=binding_index[key];warp_binding.append(bi);warp_off.append(len(key_off))
 dims=[len(j['parameters'][i]['keyforms']) for i in ps];warp_len.append(math.prod(dims))
 cells=(tuple(reversed(c)) for c in itertools.product(*[range(n) for n in reversed(dims)])) if dims else [()]
 for cell in cells:
  effect=dict(DEFAULT)
  for pi,ki in zip(ps,cell):
   p=j['parameters'][pi]
   for e in p['keyforms'][ki]['effects']:
    if e['deformer_id']!=d['id']:continue
    for a in ['rotation','translate_x','translate_y']:effect[a]+=e.get(a,DEFAULT[a])
    for a in ['scale_x','scale_y','opacity']:effect[a]*=e.get(a,DEFAULT[a])
  angle=effect['rotation']*math.pi/180;cs,sn=math.cos(angle),math.sin(angle)
  a,b=cs*effect['scale_x'],sn*effect['scale_x'];c,dd=-sn*effect['scale_y'],cs*effect['scale_y']
  px,py=d['pivot'];tx=px+effect['translate_x']-a*px-c*py;ty=py+effect['translate_y']-b*px-dd*py
  points=grid@np.array([[a,b],[c,dd]])+np.array([tx,ty])
  if d['parent'] is None:points=(points-np.array([w/2,h/2]))/ppu
  else:points=points/np.array([w,h])
  key_off.append(len(positions));positions.extend(points.reshape(-1).tolist())
  while len(positions)%16:positions.append(0.)
  key_opacity.append(effect['opacity'])
 localparams.append({'id':d['id'],'source_type':d['type'],'runtime_type':'warp','parent':d['parent'],'parameter_ids':[j['parameters'][i]['id'] for i in ps]})
count=len(j['deformers'])
for name,value in {'id':[d['id'] for d in j['deformers']],'binding_idx':warp_binding,'visible':[1]*count,'enable':[1]*count,'parent_part_idx':[-1]*count,'parent_deformer_idx':[didx.get(d['parent'],-1) for d in j['deformers']],'type':[0]*count,'local_idx':list(range(count))}.items():S['deformer_src.'+name]=value
for name,value in {'binding_idx':warp_binding,'keyform_off':warp_off,'key_len':warp_len,'vertex_count':[4]*count,'row':[1]*count,'col':[1]*count,'quad_transform':[0]*count}.items():S['warp_src.'+name]=value
S['warp_key_src.key_pos_off']=key_off;S['warp_key_src.opacity']=key_opacity
S['key_pos_src.xy']=positions;S['binding_src.key_table_idx_off']=b_off;S['binding_src.key_table_idx_len']=b_len;S['key_table_idx_src.idx']=b_kti
for name,count in {'deformers':count,'warps':count,'warp_keyforms':len(key_off),'keyform_pos':len(positions),'bindings':len(bindings),'key_table_idx':len(b_kti)}.items():m.set_count(name,count)
m.to_file(out/'zoe-front-draft-candidate.moc3')
manifest={'Version':3,'FileReferences':{'Moc':'zoe-front-draft-candidate.moc3','Textures':textures,'DisplayInfo':'zoe-front-draft-candidate.cdi3.json'},'Groups':[],'HitAreas':[]}
(out/'zoe-front-draft-candidate.model3.json').write_text(json.dumps(manifest,indent=2))
(out/'zoe-front-draft-candidate.cdi3.json').write_text(json.dumps({'Version':3,'Parameters':[{'Id':p['id'],'Name':p['name'],'GroupId':''} for p in j['parameters']],'ParameterGroups':[],'Parts':[{'Id':p.name,'Name':p.name} for p in r.parts]},indent=2))
(out/'textures.tsv').write_text(''.join(f"{l['id']}\t{out/t}\n" for l,t in zip(j['layers'],textures)))
(out/'qualification.json').write_text(json.dumps({'status':'export_candidate_unqualified','model_identity':'earlier owner-approved front skin cutout draft; latest stylized likeness not created','artwork_ready':False,'source_authoring_sha256':hashlib.sha256(authoring.read_bytes()).hexdigest(),'source_png_byte_checks':checks,'canvas':{'width':w,'height':h,'pixels_per_unit':ppu},'deformers':localparams,'reserved_unavailable_parameter_ids':[p['id'] for p in j['parameters'] if p['preview_support']=='requires_paint'],'limitations':['Exclusive original cuts lack hidden joint paint','Eye and mouth parts remain unpainted; six controls reserved without effects','Affine authored rotations encoded as native four-point warp keyforms; intermediate values interpolate vertices rather than true rotation angles','Full 3D turns, large gait/posture/wardrobe animation unsupported','CMO3/runtime candidate is not finished matching likeness artwork']},indent=2))
print('Candidate written:',len(r.meshes),'drawables',len(r.params),'params',len(j['deformers']),'native warp deformers',len(key_off),'keyforms; original PNG bytes unchanged')
