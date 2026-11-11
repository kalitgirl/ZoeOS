# Zoe Rig v5.10.00 — new canonical main avatar

**Status:** Zoe v5.10 source-art canvas is the default visual renderer in ZoeOS. The original painted/mesh visual models are retired from normal display and retained only as recovery fallbacks, not offered as alternative selectable identities.

## Source artwork — actually checked into the Git repository

- 17 individual aligned transparent 700×1000 RGBA body-art layers and the transparent composite: `character/source_art/zoe-v510/aligned/`
- Full owner-authored base rig ZIP (including 134 original components, editable layered PSD and ORA), original reference atlas ZIP and v5.10.00 walking-checkpoint ZIP: `character/source_art/zoe-v510/archives/`
- Each source archive is stored in Git as numbered binary `.partNNN` files to maintain a reliable upload size. `archive-manifest.json` pins SHA-256 for every segment and each reconstructed full ZIP.
- The new transparent primary avatar HTML (17 embedded sprites): `zoeos_ui/assets/zoe-v510-primary.html`.
- The separate v5.10 diagnostic preview remains at `zoeos_ui/assets/experimental/zoe-rig-v510/preview.html` and is not the visual runtime.
- No source is fetched from a temporary ChatGPT URL at runtime.

Check integrity, pixel identity and recover the original, unmodified ZIPs:

```sh
python scripts/verify_zoe_v510_artwork.py
python scripts/verify_zoe_v510_artwork.py --extract /tmp/zoe-v510-originals
```

## Runtime transition and retirement

The default page loads `zoe-v510-primary.js` and `zoe-v510-primary.css`. The new renderer must pass source-art SHA-256 verification, decode all 17 sprites and render once before it can become visible; only then does the page set `data-zoe-avatar="v510"` and suspend painting the old avatar. The visual is a transparent, sandboxed iframe scaled from a native 700×1000 canvas; the original `ZoeMotionRig` still owns locomotion, collision avoidance, gestures, speech-attention state and user interaction.

**Retired from normal display:** `painted-room-v0.4.2`, `zoe_body.svg` / WebGL mesh, static avatar. They remain versioned and functional solely to recover from an unavailable, corrupted or failed v5.10 renderer. Prior Live2D draft assets are authoring history, not the main Zoe character. The v5.10 artwork is now the only primary/default choice; no avatar picker.

The runtime's `ZoeV510PrimaryStatus` records readiness or fallback reason. `ZoeMotionRig.snapshot()` remains the authoritative motion-state API.

## Quality and identity limitations

The v5.10 source is an embedded-sprite HTML/canvas rig, **not** a validated Cubism `.model3.json/.moc3` native production model. It still has significant unresolved deforming-ankle and planted-foot visual artifacts, documented in `docs/architecture/ZOE_V510_DYNAMIC_RENDER_AUDIT.md`. The main-avatar migration intentionally follows the owner's direction; it does not certify natural walking, full eye tracking, lip-sync, complex hair physics or fully seamless skinning.

Production deployment outside the GitHub repository is separate. Merging this code only changes ZoeOS when that new checkout is built/run/deployed. Do not claim any already-running Mac or cloud instance changed without inspecting it.
