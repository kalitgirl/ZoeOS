# ZoeOS integration checkpoint — 1 December 2026

The current rig and wardrobe sources are not yet a unified validated release. A new offline input gate detects their engine-version mismatch. This is a development checkpoint; no artwork, voice, runtime selection or Xcode resource was promoted.

| Workstream | Verified in this run | Outstanding |
| --- | --- | --- |
| Rig and clothing | Rig v13.57.00: 13 inline JS blocks parse. Wardrobe preview: 17 blocks parse; embedded engine v13.42.00. Source hashes recorded below. | Reconcile wardrobe onto the current rig, preserving approved original artwork; then validate whole-character playback, knees, feet, blink/lashes, seams and voice/lip-sync. |
| Whisper / ONNX | Exact RC69 speech and silence WAV hashes, PCM format, lengths and silence control verified using the current paired-smoke source from PR #422 at a2963f81b7d77ee774a2a1705b9da1585d6f626d. All 10 current paired-report tests pass. | Neither Torch, Whisper nor ONNX Runtime is installed here. No actual recognition, WER, latency or voice isolation result was measured. |
| Animation tools | All 30 ZAS-LTX-05 prototype unit tests pass again, including mock worker and mocked provisioning. | Real generation and rig/voice integration remain unimplemented/unverified in this prototype. No models downloaded or paid services used. |
| GitHub | Direct inspection reports #422 and #428 mergeable; #423 also reports mergeable despite a stale search result saying otherwise. Latest inspected #422 VoxLock job 142278234901 failed with no steps or logs returned. | Hosted checks have no executed test evidence; cause of this specific run was not exposed. Native Xcode checks cannot run in this Linux environment. |

The new `scripts/check_zoe_release_inputs.py` accepts explicit local rig HTML, wardrobe HTML and extracted RC69 fixture paths. It checks inline JavaScript syntax through Node, engine-version consistency, exact audio hashes and WAV structure. It returns exit 2 for inconsistent or missing inputs and writes a JSON report. Exit 0 means static inputs are consistent only; runtime integration, inference and production readiness always remain false. It is a manually invoked development check, not an automatically enforced release workflow.

Five focused gate tests pass. The real rig/wardrobe input command returns exit 2 for the version mismatch. A matching-input CLI control returns exit 0 while retaining all unverified readiness flags. These checks do not establish visual quality or engine compatibility beyond the stated static checks.

```sh
python scripts/check_zoe_release_inputs.py \
  --rig /path/to/current-rig.html \
  --wardrobe /path/to/wardrobe-preview.html \
  --fixtures /path/to/extracted-RC69 \
  --report /path/to/release-input-results.json
python -m unittest discover -s scripts -p test_check_zoe_release_inputs.py -v
```

## Source identity

| Source | SHA-256 |
| --- | --- |
| Rig v13.57 | `38376510df7e9b1ebba756938b6bbf44f09ee57f9ae16837271b3c92a2ee1dff` |
| Wardrobe preview, current version 16 | `3ced320310bd86ed838bf4d2aa21e6108c056e62035498d6631d7d3ee9d031e0` |
| ZAS-LTX-05 ZIP | `87b0b23673101eb22cc385dbd91637033d52cf4a7b56534fa4cb0bb0f8ef1b35` |
| RC69 ZIP, current version 1 | `77005d3cc6a725efed65991223412ce252527fa6570faa8d8768a1c0698f1dc8` |

## Limits and next integration work

Playwright is installed but has no usable local Chromium executable: the system launcher points to a missing binary, and the browser download was blocked. No new rendered/browser-motion verification is claimed. Direct Git clone also lacked authentication; source access was through the connected GitHub account. No complete checkout or full-suite test was obtained.

Keep the approved 2D source assets in the existing canonical ZoeRig workline and the experimental 3D work separate. The current v13.57 base and v0.19 wardrobe should be reconciled there before new previews are promoted. This checkpoint adds validation tooling to the existing rig integration PR; it does not create another character release or replace the active native rig.
