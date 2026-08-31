# HunyuanVideo 1.5 adapter policy

HunyuanVideo 1.5 is a conditional backend of the Zoe Animation Studio sub-skill.

## Upstream

- Official repository: `https://github.com/Tencent-Hunyuan/HunyuanVideo-1.5.git`
- Official model family: `HunyuanVideo-1.5`
- Supported Zoe tasks: text-to-video and image-to-video.
- Minimum hardware hint: 14 GB GPU memory when model offloading is enabled, matching the official upstream system requirements.
- ZoeOS does not vendor Tencent code or model weights; use the official upstream repository/downloads externally.

## Territory gate

Tencent's current HunyuanVideo 1.5 licence defines its Territory as worldwide excluding the European Union, United Kingdom and South Korea. ZoeOS therefore requires explicit `territory_override_confirmed=True` for any Hunyuan route.

That flag is only a ZoeOS routing acknowledgement. It does not modify Tencent's licence, prove geographic location, or make use permitted in an excluded territory. Do not use a VPN or apparent IP location as the confirmation basis.

Hunyuan should normally be chosen explicitly by the user rather than silently replacing another generator.
