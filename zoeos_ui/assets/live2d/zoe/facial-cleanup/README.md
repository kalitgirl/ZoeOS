# Zoe facial cleanup and head layers

This package contains 29 transparent facial PNGs derived from the supplied JPEGs,
cropped copies with source-space offsets, and a six-layer facial head PSD.
The original 1280×960 canvases, feature positions and deep interior paint are
preserved. All 29 original JPEGs are included unchanged for comparison.

Open `head-layers/ZoeOS_Facial_Head_Layers.psd` for the head underpaint, two eyes,
two brows and closed mouth. The same six layers are also full-canvas RGBA PNGs.
`head-layers/Head_Layer_Proof.png` shows the underpaint and exact recomposition.
The reconstructed neutral matches the cleaned head in every RGBA pixel,
including when its six actual PSD layers are independently decoded.

`cleaned/` contains the full-canvas source layers. `cropped/` contains smaller
copies; their placement is the `qa.bbox` offset in `cleanup-report.json`.
Names use viewer-space position wherever position is known. The other variants
have not been assigned anatomical sides or registered to a common face.

White backgrounds and detached neighboring fragments were removed with
programmed matting. Enclosed iris highlights, sclera and teeth remain opaque.
The deep interior pixels are unchanged; translucent edges use estimated alpha
and regularized color to remove white halos and JPEG color noise. Across these
edges, the maximum difference when composited back onto white is 16/255 in one
channel; the worst whole-silhouette mean is 0.206/255 per channel.

Six source patches already touch their canvas boundary and remain clipped:
closed-curved eyelids A/B, closed-flat eyelids A/B, closed mouth A and open smile
with teeth. Flat-eyelid A also retains a connected bottom strip that needs
manual contour authoring. These qualifications are recorded per source; the
package does not invent their missing outlines.

The head underpaint reconstructs hidden skin only beneath the five recorded
feature masks. The original nose, head silhouette, proportions and all visible
feature pixels are preserved. See `head_layers_report.json` for exact masks,
source/matte hashes and independently verified PSD/PNG checks.

Model alignment, blink/speech keyforms and runtime activation remain pending.
This facial-only package does not change body artwork or the existing rig.

To reproduce the cleanup, install `requirements.txt`, then run:

```sh
python cleanup_facial_layers.py
python -m unittest -v test_facial_cleanup.py
python head_layers.py --matte cleaned/zoeos-facial-face-front-combined.png
```

`bundle-manifest.json` records every included file hash except its own.

## Downloads

[Layered head PSD](head-layers/ZoeOS_Facial_Head_Layers.psd) · [Head proof](head-layers/Head_Layer_Proof.png) · [All source mattes](facial-cleanup-preview.png)

- [eye-open-skin-patch-variant-a](cleaned/zoeos-facial-eye-open-skin-patch-variant-a.png)
- [eye-open-skin-patch-variant-b](cleaned/zoeos-facial-eye-open-skin-patch-variant-b.png)
- [eye-open-with-brow-variant-a](cleaned/zoeos-facial-eye-open-with-brow-variant-a.png)
- [eye-open-with-brow-variant-b](cleaned/zoeos-facial-eye-open-with-brow-variant-b.png)
- [eyebrows-two-shapes-combined](cleaned/zoeos-facial-eyebrows-two-shapes-combined.png)
- [eyelid-closed-curved-variant-a](cleaned/zoeos-facial-eyelid-closed-curved-variant-a.png)
- [eyelid-closed-curved-variant-b](cleaned/zoeos-facial-eyelid-closed-curved-variant-b.png)
- [eyelid-closed-flat-variant-a](cleaned/zoeos-facial-eyelid-closed-flat-variant-a.png)
- [eyelid-closed-flat-variant-b](cleaned/zoeos-facial-eyelid-closed-flat-variant-b.png)
- [eyelid-closed-skin-variant-a](cleaned/zoeos-facial-eyelid-closed-skin-variant-a.png)
- [eyelid-closed-skin-variant-b](cleaned/zoeos-facial-eyelid-closed-skin-variant-b.png)
- [face-front-combined](cleaned/zoeos-facial-face-front-combined.png)
- [iris-purple-highlighted-variant-b](cleaned/zoeos-facial-iris-purple-highlighted-variant-b.png)
- [iris-purple-highlighted](cleaned/zoeos-facial-iris-purple-highlighted.png)
- [mouth-closed-variant-a](cleaned/zoeos-facial-mouth-closed-variant-a.png)
- [mouth-closed-variant-b](cleaned/zoeos-facial-mouth-closed-variant-b.png)
- [mouth-closed-variant-c](cleaned/zoeos-facial-mouth-closed-variant-c.png)
- [mouth-closed-variant-d](cleaned/zoeos-facial-mouth-closed-variant-d.png)
- [mouth-closed-variant-e](cleaned/zoeos-facial-mouth-closed-variant-e.png)
- [mouth-closed-variant-f](cleaned/zoeos-facial-mouth-closed-variant-f.png)
- [mouth-open-tongue-extended-variant-a](cleaned/zoeos-facial-mouth-open-tongue-extended-variant-a.png)
- [mouth-open-tongue-extended-variant-b](cleaned/zoeos-facial-mouth-open-tongue-extended-variant-b.png)
- [mouth-open-tongue-extended-variant-c](cleaned/zoeos-facial-mouth-open-tongue-extended-variant-c.png)
- [mouth-open-tongue-extended-with-edge-content](cleaned/zoeos-facial-mouth-open-tongue-extended-with-edge-content.png)
- [mouth-open-tongue-visible](cleaned/zoeos-facial-mouth-open-tongue-visible.png)
- [mouth-parted-teeth](cleaned/zoeos-facial-mouth-parted-teeth.png)
- [mouth-parted-variant-b](cleaned/zoeos-facial-mouth-parted-variant-b.png)
- [mouth-smile-open-teeth](cleaned/zoeos-facial-mouth-smile-open-teeth.png)
- [mouth-smile-teeth-closed](cleaned/zoeos-facial-mouth-smile-teeth-closed.png)
