"""Review-only ankle alignment, preserving source aspect ratio and orientation."""
import math
from PIL import Image


def align(sprite, ankle, target_ankle, source_width, target_width, canvas=(700, 1000)):
    """Map an explicit ankle landmark onto the destination, never mirror artwork."""
    if sprite.mode != 'RGBA' or sprite.getbbox() is None:
        raise ValueError('invalid_sprite')
    if not all(len(p) == 2 and all(math.isfinite(v) for v in p) for p in (ankle, target_ankle)):
        raise ValueError('invalid_landmark')
    if not (0 <= ankle[0] < sprite.width and 0 <= ankle[1] < sprite.height):
        raise ValueError('source_ankle_outside_sprite')
    if not all(math.isfinite(v) and v > 0 for v in (source_width, target_width)):
        raise ValueError('invalid_ankle_width')
    scale = target_width / source_width
    if not 0.1 <= scale <= 4:
        raise ValueError('unsafe_scale')
    if not all(isinstance(v, int) and 0 < v <= 4096 for v in canvas):
        raise ValueError('invalid_canvas')
    width = max(1, round(sprite.width * scale))
    height = max(1, round(sprite.height * scale))
    sx, sy = width / sprite.width, height / sprite.height
    left = round(target_ankle[0] - ankle[0] * sx)
    top = round(target_ankle[1] - ankle[1] * sy)
    if left < 0 or top < 0 or left + width > canvas[0] or top + height > canvas[1]:
        raise ValueError('aligned_sprite_outside_canvas')
    resized = sprite.resize((width, height), Image.Resampling.LANCZOS)
    result = Image.new('RGBA', canvas)
    result.alpha_composite(resized, (left, top))
    actual = [left + ankle[0] * sx, top + ankle[1] * sy]
    return result, {'scale': [sx, sy], 'offset': [left, top], 'ankle': actual,
                    'ankle_error_px': math.dist(actual, target_ankle),
                    'mirrored': False, 'activation_ready': False}
