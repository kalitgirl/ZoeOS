from __future__ import annotations
import json, sys
from pathlib import Path

def main():
    request_path = Path(sys.argv[1])
    req = json.loads(request_path.read_text())

    # Imports intentionally happen only inside the runner so KaliForge3D can
    # start and diagnose itself even when heavy model dependencies are absent.
    import torch
    from hy3dgen.shapegen import Hunyuan3DDiTFlowMatchingPipeline

    pipeline = Hunyuan3DDiTFlowMatchingPipeline.from_pretrained(
        req["model_id"],
        subfolder=req["subfolder"],
        use_safetensors=True,
        device="cuda",
    )

    images = {
        "front": req["views"]["front"],
        "left": req["views"]["left"],
        "back": req["views"]["back"],
    }

    generator = torch.manual_seed(int(req.get("seed", 12345)))

    result = pipeline(
        image=images,
        num_inference_steps=int(req.get("num_inference_steps", 30)),
        octree_resolution=int(req.get("octree_resolution", 380)),
        num_chunks=int(req.get("num_chunks", 20000)),
        generator=generator,
    )

    mesh = result[0]
    output = Path(req["output_glb"])
    output.parent.mkdir(parents=True, exist_ok=True)
    mesh.export(output)

    if not output.exists() or output.stat().st_size < 1024:
        raise RuntimeError("Backend returned no usable GLB.")

    print(f"Generated: {output}")

if __name__ == "__main__":
    main()
