# Zoe earlier draft — genuine Cubism export qualification

This package exports the existing 24-layer `zoe-front-draft.psd`/`authoring.json` cutout draft. It is **incomplete artwork and an earlier likeness**, not the requested latest polished character, a finished rig, or a production model. It must not automatically replace the active ZoeOS avatar.

The MOC3 contains 24 original drawable IDs, 24 independently bound original texture PNGs, 26 native warp deformers preserving the original parent hierarchy, and 30 parameter IDs. Twenty-four affine draft controls affect geometry. Six eye/mouth controls are retained as reserved IDs with no authored effect: `ParamEyeLOpen`, `ParamEyeROpen`, `ParamEyeBallX`, `ParamEyeBallY`, `ParamMouthOpenY`, and `ParamMouthForm`. EyeBlink/LipSync groups, expressions, physics and motions are not supplied by this package.

`zoe-front-draft-candidate.cmo3` is a real reconstructed authoring candidate produced by Umamo 0.4.0. Its editable rest meshes are rebased to canvas space using Umamo's documented API; keyforms retain parent-deformer coordinates. Umamo reads this CMO3 back and genuinely exports `zoe-front-draft-roundtrip.moc3`. The tool reports `MissingSourceArt(pageCount=24)` because this conversion reconstructs image chains from separate runtime texture pages rather than preserving a PSD source-art inventory. Use the original layered PSD and PNGs for artwork editing. Opening this file in the official Cubism Editor is **untested** on this Linux host.

All original texture files are byte-identical to their source PNGs. This export does not repaint rough edges, add hidden joint overlap, or create blink/mouth interiors. Large turns, walking, wardrobe deformation and broad pose changes remain unsupported by the cutout artwork. Original affine rotation nodes are represented as native four-point warp keyforms: authored endpoints preserve source transforms, while intermediate parameter values interpolate vertices rather than exact rotation angles. The CMO rebase uses Float arrays and introduces small roundtrip rounding, recorded by the independent qualification report.

`qualification-summary.json` records the exact final-artifact checks with official Cubism Core 6.0.1 and browser WebGL. Neutral rendering matches the source PNG exactly. Across 85 source keyform cases, source geometry agrees within 0.000202 pixels for the direct candidate and 0.025490 pixels after the CMO3 roundtrip, below the declared 0.05-pixel qualification tolerance. Browser checks passed four poses with zero errors; subpixel rounding causes small nearest-sampling pixel differences in three non-neutral poses, explicitly recorded in the report. These checks qualify file/runtime mechanics within this stated scope; they do not qualify artwork readiness. `qualification.json` describes source hashes, hierarchy and unavailable controls and retains the builder's initial unqualified status. The separate final summary supplies the actual verification evidence. `inventory.json` and `SHA256SUMS.txt` pin the delivered bytes.

## Rebuild outside the runtime repository

The four files in `rebuild/` are project-authored glue; they contain no copied third-party implementation. Third-party compiler code and official Core remain external. The exact pins, checksums and licenses are in `dependencies.json` and `ATTRIBUTION.md`.

Prerequisites: Python 3.12, NumPy 2.3.5, Pillow 12.3.0, Git, curl and a Java 21 JDK supporting source-file execution. A minimal preparation sequence is:

```sh
export_tools=/workspace/zoeos-authoring-tools
mkdir -p "$export_tools"
git clone https://github.com/enoughdrama/live2d-autorig-claude.git "$export_tools/moc3-writer"
git -C "$export_tools/moc3-writer" checkout --detach 9c21423559cd4dafebf4c4304f1b2dacdd9f7d31
curl --fail --location --output "$export_tools/umamo-linux-x64-0.4.0.jar" https://github.com/umamoorg/umamo/releases/download/v0.4.0/umamo-linux-x64-0.4.0.jar
python -m venv "$export_tools/venv"
"$export_tools/venv/bin/python" -m pip install numpy==2.3.5 Pillow==12.3.0
```

For example, from this package's directory, rebuilding into an isolated output folder uses:

```sh
PATH="$export_tools/venv/bin:$PATH" bash rebuild/rebuild-draft.sh \
  /workspace/ZoeOS "$export_tools" /workspace/scratch/zoe-draft-rebuilt
python rebuild/write-inventory.py /workspace/scratch/zoe-draft-rebuilt
```

The wrapper verifies the external writer's exact clean Git commit and the Umamo JAR checksum before running. It reads the original `zoeos_ui/assets/live2d/zoe/authoring.json`, copies each source PNG unchanged, and creates genuine MOC3/CMO3 output using the pinned external encoders. Canvas dimensions/origin are stored in pixels, with 450 pixels per unit. Raw Y-down texture V is correctly loaded by Core's coordinate conversion. Each layer retains its own texture, avoiding flattened shared-atlas paint contamination.

MOC3 and model semantics rebuild reproducibly from these inputs. Umamo generates new internal CMO3 GUIDs, so identical CMO3 bytes are not promised. Changed outputs require fresh consistency, actual parameter/drawable geometry, neutral texture fidelity and render checks; copying an old qualification report does not validate a rebuild.

The official Native SDK archive used for private verification was 5-r.5, containing Core 6.0.1. Obtain official SDK/Core through Live2D under its applicable license when rerunning those checks. Neither the Core binary nor the GPL authoring tool is bundled here.
