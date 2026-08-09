# ZoeForge execution bridge

ZoeForge is invoked from the single ZoeOS interface. The bundled v1.1 engine
accepts the validated multiview jobs under `jobs/` and produces a real GLB. It
attempts USDZ export only when validation passes and a genuine converter is
installed; it never renames a GLB to fake a USDZ file.

## Local CUDA mode

Install Tencent Hunyuan3D-2 in a CUDA-capable Linux environment, then set:

```bash
export KALIFORGE3D_HUNYUAN_REPO=/path/to/Hunyuan3D-2
python -m skills.zoeforge.runner health
python -m skills.zoeforge.runner generate
```

## Private GPU worker mode

On the CUDA machine:

```bash
export KALIFORGE3D_HUNYUAN_REPO=/path/to/Hunyuan3D-2
export KALIFORGE3D_WORKER_TOKEN='choose-a-private-token'
python skills/zoeforge/engine/worker_server.py --host 0.0.0.0 --port 8891
```

On the ZoeOS machine:

```bash
export KALIFORGE3D_LIVE_BACKEND_URL=http://GPU-HOST:8891
export KALIFORGE3D_WORKER_TOKEN='the-same-private-token'
python run_zoeos.py
```

Open ZoeOS and press **Generate Zoe 3D**. The UI submits the canonical
`zoe-nautical-v1` job and polls its real status; it does not display a fake
generation state when the GPU backend is unavailable.
