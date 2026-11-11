# Source-coordinate facial head layers

This facial-only head uses the supplied source face at its original 1280×960 canvas and landmark positions. `ZoeOS_Facial_Head_Layers.psd` contains six real pixel layers: continuous Face_Underpaint, two viewer-space eye layers, two eyebrow layers and the closed-mouth layer. Each layer is also supplied as a full-canvas RGBA PNG.

The source face, nose, contour and feature pixels were not resized or repositioned. Programmed biharmonic interpolation supplies hidden skin only inside the five recorded feature masks; the actual masks are in `masks/`. Overlay RGB samples retain the common source matte. PNG neutral recomposition and independently decoded PSD-layer recomposition exactly match `Source_Head_Matted.png` in every RGBA sample. PSD's 8-bit white-matted merged preview differs by at most one display level when composited over white.

`Head_Layer_Proof.png` shows the common matte, the skin underpaint and exact neutral recomposition. Eye-region blush is smoothly continued from surrounding source paint; it is reconstructed hidden paint, not recovered original pixels. Every region outside the inpaint masks retains the common matte byte-for-byte.

Names specify viewer-space position; they do not assume anatomical left/right from screenshot ordering. The derived head is not yet aligned to the earlier full-body model, and no facial keyforms or production activation are supplied by this cleanup. See `../head_layers_report.json` for source/matte hashes and checks.

Reproduce and verify from this bundle's root with:

```sh
python head_layers.py --matte cleaned/zoeos-facial-face-front-combined.png
```

This validates the source checksum, shared matte, all output layer pixels, untouched areas, alpha continuity, neutral recomposition, PSD layer decoding and merged-preview display error. Exact installed dependency versions are recorded in `../head_layers_report.json`. Independent visual review confirmed the earlier upper-eye shadow arcs are resolved and the skin/blush transitions are smooth. Original source softness and tiny native-scale silhouette stepping remain; this is an authoring candidate, not a claim of production activation.
