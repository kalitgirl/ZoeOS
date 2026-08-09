# KaliForge3D v0.4 GPU Backend Setup

## Recommended first backend
**Tencent Hunyuan3D-2mv**

KaliForge3D v0.4 is wired specifically for the multiview model:
- model: `tencent/Hunyuan3D-2mv`
- subfolder: `hunyuan3d-dit-v2-mv`

The model weights are not included in this ZIP.

## Why this backend
It accepts controlled multiview shape generation. KaliForge3D routes:
- front → front
- side → left
- back → back
- 3/4 → retained as a QA/reference image rather than falsely labelling it as another side

## Setup concept
1. Install the official Tencent Hunyuan3D-2 repository in a CUDA-capable Linux environment.
2. Install its dependencies.
3. Make sure PyTorch sees the NVIDIA GPU.
4. Set `KALIFORGE3D_HUNYUAN_REPO` to the checked-out repository directory.
5. Run `python diagnostics.py`.
6. Run the KaliForge3D pipeline.

## Hardware reality
This is a large neural 3D model. The internal preprocessing code runs on ordinary hardware, but actual reconstruction requires a supported CUDA GPU and enough VRAM.

## Next v0.5 target
- automatic anatomical left/right side classification
- retry with lower-memory settings
- texture stage using the 3/4 reference
- automatic preview renders for validation
