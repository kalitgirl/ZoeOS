# HunyuanVideo 1.5 adapter policy

HunyuanVideo 1.5 is tracked by the Zoe Animation Studio sub-skill for future compatibility review, but it is currently an excluded backend.

## Upstream

- Official repository: `https://github.com/Tencent-Hunyuan/HunyuanVideo-1.5.git`
- Official model family: `HunyuanVideo-1.5`
- Upstream capabilities include text-to-video and image-to-video.
- Official minimum hardware hint: 14 GB GPU memory when model offloading is enabled.
- ZoeOS does not vendor Tencent code or model weights.

## UK licence gate

Tencent's current HunyuanVideo 1.5 licence expressly states that the agreement does not apply in the European Union, United Kingdom or South Korea and defines its Territory as worldwide excluding those places. It grants rights for the Territory only and describes use outside the Territory as unlicensed and unauthorized.

For Zoe Animation Studio's intended private local UK use, HunyuanVideo therefore remains excluded. Zoe must not route to it through `territory_override_confirmed` or another local override while that licence wording remains in force.

This is a ZoeOS compatibility policy, not a modification of Tencent's licence. Reassess the official upstream licence if Tencent changes the Territory or otherwise grants terms that cover the intended UK use.
