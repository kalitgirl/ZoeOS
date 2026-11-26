# Zoe v5.10 original source restoration

The canonical primary avatar is the verified, sandboxed v5.10 source-art runtime
described in [the migration guide](ZOE_V510_PRIMARY_MIGRATION.md). Its later
joint smoothing, foot-contact adapters and painted recovery path remain active.

The original three authoring archives and all 17 aligned PNGs were committed by
that migration under `character/source_art/zoe-v510/`. The single canonical
`archive-manifest.json` pins their archive and segment SHA-256 hashes. The archive
segments are not duplicated or rechunked here.

Restore byte-exact ZIP files to a new directory with:

```sh
python scripts/restore_zoe_v510_source_archives.py --output-dir /path/to/originals
```

Without `--output-dir`, the destination is
`character/source_art/zoe-v510/restored/`. The command validates every segment
and complete archive before creating output. It refuses to overwrite any ZIP.
It does not extract archive contents or execute scripts from them.

The original `layer_manifest.json` is retained alongside the canonical aligned
PNG directory, with `render_bounds.json` crop metadata. Their `Aligned_PNG/`
paths describe the original base-rig archive layout; corresponding checked-in
files live in `character/source_art/zoe-v510/aligned/`. Tests bind each of the 17
layer hashes to those actual canonical files. This metadata is for source
authoring and does not choose or change the active renderer.

The private repository contains original source artwork. Restored files remain
local to the chosen output directory; this command does not deploy ZoeOS or
publish assets.
