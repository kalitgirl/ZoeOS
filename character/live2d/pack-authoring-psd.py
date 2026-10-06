"""Pack existing aligned PNG cutouts into an RGB/8 PSD without repainting.

The layer pixel data and positions come from the authoring manifest. This is
format packaging, not a Cubism exporter. The browser build recipe owns cuts.
"""
from pathlib import Path
import hashlib
import json

from PIL import Image
from psd_tools import PSDImage
from psd_tools.api.layers import PixelLayer

ROOT = Path(__file__).resolve().parents[2]
TARGET = ROOT / "zoeos_ui/assets/live2d/zoe"


def main():
    manifest_file = TARGET / "authoring.json"
    manifest = json.loads(manifest_file.read_text())
    # RGBA selects real per-layer transparency channels rather than separate
    # pixel masks, which Cubism's PSD importer can treat differently.
    psd = PSDImage.new("RGBA", (manifest["canvas"]["width"], manifest["canvas"]["height"]), color=(0, 0, 0, 0))
    for layer in sorted(manifest["layers"], key=lambda item: item["draw_order"]):
        x, y, _, _ = layer["bounds"]
        file = ROOT / "zoeos_ui" / layer["url"].lstrip("/")
        with Image.open(file) as image:
            PixelLayer.frompil(image, psd, name=layer["name"], top=y, left=x)
    output = TARGET / "zoe-front-draft.psd"
    psd.save(output)
    manifest["artifacts"]["psd"] = {
        "url": "/assets/live2d/zoe/zoe-front-draft.psd",
        "sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
    }
    manifest_file.write_text(json.dumps(manifest, indent=2) + "\n")
    (ROOT / "character/live2d/authoring.json").write_bytes(manifest_file.read_bytes())
    print(f"Packed {len(manifest['layers'])} named layers: {output}")


if __name__ == "__main__":
    main()
