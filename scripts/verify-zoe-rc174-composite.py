#!/usr/bin/env python3
"""Compile the isolated native Metal composite of all 17 canonical artwork layers."""
import base64,json,pathlib,re,subprocess,tempfile
root=pathlib.Path(__file__).resolve().parent.parent
rig=root/'macOS/ZoeOS/ZoeOS/ZoeRig/Zoe_Rig_v12.93.html'
layers=json.loads(re.search(r'const layers=(\[.*?\]);',rig.read_text(),re.S).group(1))
with tempfile.TemporaryDirectory(prefix='zoe-rc174-') as tmp:
    tmp=pathlib.Path(tmp);specs=[]
    for i,layer in enumerate(layers):
        p=tmp/f'layer-{i}.png';p.write_bytes(base64.b64decode(layer['data'].split(',',1)[1]))
        specs.append(dict(file=p.name,index=i,**{k:layer[k] for k in ('x','y','w','h')}))
    manifest=tmp/'layers.json';manifest.write_text(json.dumps(specs))
    binary=tmp/'review'
    subprocess.run(['xcrun','swiftc','-O',str(root/'scripts/native/zoe-rc174-composite.swift'),'-o',str(binary)],check=True)
    run=subprocess.run([str(binary),str(manifest)],check=True,capture_output=True,text=True)
    results=json.loads(run.stdout)
    if not results or any(r['frames']!=8 or r['layers']!=17 or r['overlapSamples']==0 for r in results):raise SystemExit('incomplete native validation')
    if any(r['maxChannelDelta']>1 or r['pixelsAboveTwo'] or r['textureUploads']!=17 or r['drawCalls']!=136 or r['triangles']!=17408 for r in results):raise SystemExit('native composite review tolerance exceeded')
    print(json.dumps(results,indent=2))
