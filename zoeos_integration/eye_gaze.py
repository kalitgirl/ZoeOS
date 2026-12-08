"""Local gaze geometry. All coordinates use viewer-space image axes."""
from math import hypot, isfinite


def _number(value):
    return type(value) in (int, float) and isfinite(value)


def gaze_offset(x, y, *, travel_x, travel_y):
    """Bound diagonal movement to an ellipse of registered safe travel."""
    if not all(_number(v) for v in (x, y, travel_x, travel_y)):
        raise ValueError("invalid_gaze_number")
    if not -1 <= x <= 1 or not -1 <= y <= 1 or not 0 <= travel_x <= 4096 or not 0 <= travel_y <= 4096:
        raise ValueError("invalid_gaze_range")
    scale = max(1.0, hypot(x, y))
    return x / scale * travel_x, y / scale * travel_y


def eye_pose(x, y, *, iris_center, travel_x, travel_y):
    """Iris and pupil move together; eyelids and lashes are not transformed."""
    if len(iris_center) != 2 or not all(_number(v) for v in iris_center):
        raise ValueError("invalid_iris_center")
    dx, dy = gaze_offset(x, y, travel_x=travel_x, travel_y=travel_y)
    center = (iris_center[0] + dx, iris_center[1] + dy)
    return {"iris_center": center, "pupil_center": center, "offset": (dx, dy),
            "clip_to_eyelid_aperture": True, "preserve_eyelashes": True,
            "eyelid_transform": False, "artwork_changed": False}
