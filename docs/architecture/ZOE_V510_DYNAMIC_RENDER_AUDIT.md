# Zoe v5.10 dynamic rendered audit — experimental quality gate

## Why this exists

In a local Chromium review of the **exact owner-supplied** v5.10 HTML checkpoint, the 700 × 1000 stage had a CSS display height of **over 14,000 pixels** because its parent flex row was stretching the stage to match the very tall controls panel. This is a **layout bug**, independent of rig artwork. The checksum-pinned importer now adds `align-items:flex-start` to that exact flex declaration. We verified the resulting stage is 700 × 1000 CSS pixels in Chromium, matching its drawing buffer. The v5.00 walking review importer receives the same verified narrow CSS correction.

Both changes are applied only after the original owner ZIP integrity verification; the original source archives remain unchanged. The v5.10 staged preview SHA-256 is `afcdff39202af2f6fa21c078c9cbe8bdf95998f960add25f69db0f9797f26d63`; the v5.00 review preview SHA-256 is `8d662968eb79fffb967999ddb43db7eebfe9391e3d86003baa6e90be31b489a4`. The v5.10 diagnostic wrapper checks its new staged hash, so previously staged previews must be re-imported after intentionally removing the old experimental directory.

## Reproducible browser test using private source art

In your ZoeOS checkout on your Mac or test machine, with the original `Zoe_Rig_v5.10.00_Pose_Difference_Heatmap.zip`:

```sh
python3 -m pip install playwright Pillow
python3 -m playwright install chromium
python3 scripts/audit_zoe_v510_dynamic.py /path/to/Zoe_Rig_v5.10.00_Pose_Difference_Heatmap.zip --output ./zoe-v510-audit
```

Outputs: `dynamic_pose_audit.json` and `pose_sweep_contact_sheet.png`. The browser runs entirely against the verified embedded HTML and images, with no network navigation and no artwork uploaded to GitHub.

The authoring test draws 24 deterministic, **illustrative** angle poses (two labelled half-cycle support windows) and samples 8 joint centres (left/right knees, ankles, elbows and wrists), counting alpha coverage in an 11 px radius. This is an automated rendered-alpha *risk signal*, not expert visual approval.

## Findings from the original local Chromium run

- All 17 embedded source PNGs decoded. No page JavaScript exceptions occurred in the 24-frame sweep.
- Corrected stage rendered at **700 × 1000 CSS pixels**, not a multi-thousand-pixel flex-stretched column.
- The maximum *raw, unanchored kinematic ankle-proxy displacement* in the two illustrative support windows was approximately **153 px per side**. This is not measured real ZoeOS gait-foot sliding, because synthetic test angles do not enforce world-space contact, and this metric tracks an FK proxy rather than the visible sole.
- The joint-centre alpha samples were fully covered at the knees and elbows in the selected frames, but both ankle-centre regions had zero alpha coverage in at least one sampled extreme pose. The wrist-centre minimum coverage remained above 83%. Transparent pivots are a **seam-risk flag**, not proof of an actual anatomical gap.

The full JSON and frame contact sheet are delivered separately to the owner; large raw sprites and derived full-body frames remain out of this private repository unless explicitly added as source assets.

## Promotion requirements (currently BLOCKED)

The motion-preview adapter still feeds angle-only joints; it cannot enforce the world-space foot locks computed by ZoeGaitPose at the actual rendered soles. Source pose labels alone are not ground truth. Before changing the active avatar:

1. Add **true rendered foot-contact locking** and measure visual sole drift in pixels through at least two complete walking cycles, turns, pauses and support transfers.
2. Inspect v5 seam continuity at ankles, hips, wrists, knees and elbows across a multi-pose sweep. Correct distal bone attachment/skin overlap where needed.
3. Verify natural head turns, independent eye gaze, mouth/voice sync, hair physics and canonical Zoe appearance; these are not demonstrated by the current checkpoint.
4. Run desktop/mobile browser acceptance, missing-asset fallback and regression tests against the real staged package.
5. Explicitly approve the production switch after reviewing frame captures.

This PR is source-check and diagnostic only: it does not activate a new avatar or change voice, identity or the live runtime.
