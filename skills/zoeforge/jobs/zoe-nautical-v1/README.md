# Zoe nautical multiview job v1

This folder contains the canonical four-view source package prepared for a
ZoeForge 3D reconstruction of Zoe.

## Inputs

- `views/01_front.jpeg` — clean full-body front reference
- `views/02_three_quarter.jpeg` — three-quarter turnaround reference
- `views/03_side.jpeg` — left-profile turnaround reference
- `views/04_back.jpeg` — rear turnaround reference
- `views/views_manifest.json` — canonical identity and view-role manifest
- `views/fusion_manifest.json` — strict single-character fusion constraints
- `Zoe_ZoeForge_Multiview_Job_v1.zip` — portable upload bundle containing the
  same source views and manifests

## Intended output

Generate exactly one unified, closed-surface 3D character while preserving
Zoe's pink wavy hair silhouette, captain hat, purple sweater, heart jewellery,
stockings, boots, proportions, and identity across all views.

This is a source job, not a generated mesh. A `.glb` or `.usdz` output should
only be checked in after the configured ZoeForge 3D worker successfully runs
the job and passes the validation constraints in `fusion_manifest.json`.
