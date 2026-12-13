#!/usr/bin/env python3
"""Compile native Metal review against unchanged embedded canonical artwork."""
import base64,json,pathlib,re,subprocess,tempfile
root=pathlib.Path(__file__).resolve().parent.parent
rig=root/'macOS/ZoeOS/ZoeOS/ZoeRig/Zoe_Rig_v12.93.html'
layers=json.loads(re.search(r'const layers=(\[.*?\]);',rig.read_text(),re.S).group(1))
with tempfile.TemporaryDirectory(prefix='zoe-rc173-') as tmp:
    tmp=pathlib.Path(tmp)
    files=[]
    for i in (1,2,9,11):
        p=tmp/f'layer-{i}.png';p.write_bytes(base64.b64decode(layers[i]['data'].split(',',1)[1]));files.append(p)
    binary=tmp/'review'
    subprocess.run(['xcrun','swiftc','-O',str(root/'scripts/native/zoe-rc173-metal.swift'),'-o',str(binary)],check=True)
    run=subprocess.run([str(binary),*map(str,files)],check=True,capture_output=True,text=True)
    results=json.loads(run.stdout)
    if not results or len(results)%4 or any(r['frames']!=8 or r['exactFrames']!=8 or r['differingPixels']!=0 or r['maxChannelDelta']!=0 or r['textureUploads']!=1 or r['vertexBuffers']!=1 or r['indexBuffers']!=1 for r in results):
        raise SystemExit('RC173: exact native reference validation failed')
    print(json.dumps(results,indent=2))
