"""Source-space blink geometry; no artwork mutation or renderer activation."""
from math import isfinite


def blink_geometry(upper, lower, openness):
    """Return paired lid/lash paths from manually registered matching landmarks.

    Coordinates are image-space (y increases down). The upper lid covers 80%
    of the original aperture at closure; the lower lid covers the remainder.
    Lashes follow the upper path, not a separate opacity animation.
    """
    if type(openness) not in (int, float) or not isfinite(openness) or not 0 <= openness <= 1:
        raise ValueError("invalid_openness")
    if not 3 <= len(upper) == len(lower) <= 128:
        raise ValueError("invalid_landmark_count")
    for path in (upper, lower):
        if any(len(p) != 2 or any(type(v) not in (int, float) or not isfinite(v) for v in p) for p in path):
            raise ValueError("invalid_landmark")
    if tuple(upper[0]) != tuple(lower[0]) or tuple(upper[-1]) != tuple(lower[-1]):
        raise ValueError("eye_corners_must_match")
    top, bottom = [], []
    previous_x = float("-inf")
    for (x, u), (lx, l) in zip(upper, lower):
        if x != lx or x <= previous_x or u > l:
            raise ValueError("unaligned_or_crossed_lids")
        previous_x = x
        seam = u + 0.8 * (l - u)
        top.append((x, seam + (u - seam) * openness))
        bottom.append((x, seam + (l - seam) * openness))
    return {"upper": top, "lower": bottom, "upper_lash_path": list(top),
            "lower_lash_path": list(bottom), "artwork_changed": False}
