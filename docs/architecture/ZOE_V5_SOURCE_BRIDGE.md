# Zoe v5.00.00 — base artwork and atlas source bridge

This import records the two owner-supplied authoring archives for ZoeOS without changing the active painted avatar or voice controllers.

## Verified inputs

- Base archive SHA-256: `e4dcb6204c238d5ab2fabb79bdf193b71e153f4e21a5882ebab9f96476d8f7b4`
- Atlas archive SHA-256: `0233f6c084b27a9b44eb6de9c6c11ff8fbde04ce9763dac23eeeae74c5b8b714`
- 17 full-canvas PNG layers (700 x 1000), 134 original component PNGs and both PSD/ORA editor files, plus 10 reference images and joint attachment guidance.

**Verified local comparison:** All 17 PNG sprites embedded in the corrected v5.00.00 HTML walking preview are pixel-for-pixel identical to the crops of the matching aligned PNG layers in the base archive. Matching names and canvas alone would not establish this; the comparison used decoded RGBA pixels of each sprite and crop.

## Usage

In a checkout of ZoeOS, with original owner-supplied ZIP files available:

```sh
python3 -m pip install Pillow
python3 scripts/import_zoe_v5_source_assets.py /path/to/Zoe_Base_2D_Rig.zip /path/to/Zoe_Rig_Reference_Atlas_v1.zip --v5-package /path/to/ZoeOS_Zoe_Rig_v5.00.00_Tested_Import_Package.zip --verify-only
python3 scripts/import_zoe_v5_source_assets.py /path/to/Zoe_Base_2D_Rig.zip /path/to/Zoe_Rig_Reference_Atlas_v1.zip --v5-package /path/to/ZoeOS_Zoe_Rig_v5.00.00_Tested_Import_Package.zip
```

The importer verifies the complete source archives, all aligned-layer hashes, the editor files, 10 reference hashes and, with `--v5-package`, all 17 identical image crops. Sources are copied unchanged into `character/authoring_sources/zoe-v5-compatible/`, outside the web-served assets directory. No automatic overwrites or renderer replacements occur.

## Remaining limitations

This is an **authoring-source** integration only. Both uploads are raster/image source packages, not a completed Live2D Cubism project/model. The v5.00.00 walking preview is an experimental HTML/canvas rig, and its atlas does not prove proper skeletal joint overlap, natural foot contact, mouth animation or production identity fidelity. It is not safe to make it the persistent renderer without authored Cubism assets and separate on-screen acceptance tests.

The large 4.2 MB atlas ZIP and 7 MB base ZIP are not committed in this PR. The user-provided source files and a companion verified bridge ZIP are available within the conversation. The importer creates project source files only when someone runs it against these real archives in a checkout. GitHub CI tests the importer code and boundary, not the private source art.
