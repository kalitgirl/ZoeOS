"""Plan a straight, collision-checked staging move in viewport CSS pixels."""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class Staging:
    center: tuple[float, float]
    side: str
    distance: float


def _vector(value, n):
    if not isinstance(value, (tuple, list)) or len(value) != n or any(
        type(v) not in (int, float) or not math.isfinite(v) for v in value
    ):
        raise ValueError("Invalid geometry")
    return tuple(value)


def _rect(rect, w, h):
    x, y, rw, rh = _vector(rect, 4)
    if rw <= 0 or rh <= 0 or x < 0 or y < 0 or x+rw > w or y+rh > h:
        raise ValueError("Rectangle outside viewport")
    return x, y, x+rw, y+rh


def _hits(a, b, box):
    # Closed swept segment against an expanded obstacle (slab intersection).
    lo, hi = 0., 1.
    for i in (0, 1):
        delta = b[i]-a[i]
        lower, upper = box[i], box[i+2]
        if delta == 0:
            if not lower <= a[i] <= upper:
                return False
            continue
        t0, t1 = sorted(((lower-a[i])/delta, (upper-a[i])/delta))
        lo, hi = max(lo, t0), min(hi, t1)
        if lo > hi:
            return False
    return True


def plan_staging(viewport, avatar_center, footprint, target, *, obstacles=(), gap=12.):
    """Return a reachable centre or None. All dimensions are CSS pixels.

    Footprint is a conservative axis-aligned full-body bounding box. No path
    around obstacles is claimed; touching the protected gap is disallowed.
    """
    w, h = _vector(viewport, 2)
    ax, ay = _vector(avatar_center, 2)
    fw, fh = _vector(footprint, 2)
    if w <= 0 or h <= 0 or fw <= 0 or fh <= 0 or type(gap) not in (int,float) or not math.isfinite(gap) or gap < 0:
        raise ValueError("Invalid viewport, footprint or gap")
    hx, hy = fw/2, fh/2
    def inside(p):
        return hx <= p[0] <= w-hx and hy <= p[1] <= h-hy
    start = (ax, ay)
    if not inside(start):
        raise ValueError("Avatar footprint starts outside viewport")
    tx, ty, right, bottom = _rect(target, w, h)
    protected = [_rect(r, w, h) for r in obstacles] + [(tx,ty,right,bottom)]
    expanded = [(x-hx-gap,y-hy-gap,r+hx+gap,b+hy+gap) for x,y,r,b in protected]
    cx, cy = (tx+right)/2, (ty+bottom)/2
    # One extra pixel keeps candidates strictly outside closed collision boxes.
    options = (("left", (tx-hx-gap-1,cy)), ("right", (right+hx+gap+1,cy)),
               ("above", (cx,ty-hy-gap-1)), ("below", (cx,bottom+hy+gap+1)))
    valid = [Staging(p, side, math.dist(start,p)) for side,p in options
             if inside(p) and not any(_hits(start,p,box) for box in expanded)]
    return min(valid, key=lambda c:c.distance, default=None)
