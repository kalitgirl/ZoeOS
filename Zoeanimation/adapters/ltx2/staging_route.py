"""Bounded visibility-graph routes for an axis-aligned avatar footprint.

Coordinates are viewport CSS pixels. A route is valid only for the supplied
static geometry; a host must revalidate after layout or footprint changes.
"""
from dataclasses import dataclass
import heapq
import math
from .staging import _vector, _rect, _hits


@dataclass(frozen=True)
class StagingRoute:
    waypoints: tuple[tuple[float, float], ...]
    side: str
    distance: float

    @property
    def center(self):
        return self.waypoints[-1]


def plan_route(viewport, avatar_center, footprint, target, *, obstacles=(), gap=12.):
    w, h = _vector(viewport, 2)
    start = _vector(avatar_center, 2)
    fw, fh = _vector(footprint, 2)
    if w <= 0 or h <= 0 or fw <= 0 or fh <= 0 or type(gap) not in (int,float) or not math.isfinite(gap) or gap < 0:
        raise ValueError("Invalid viewport, footprint or gap")
    hx, hy = fw/2, fh/2
    def inside(p):
        return hx <= p[0] <= w-hx and hy <= p[1] <= h-hy
    if not inside(start):
        raise ValueError("Avatar footprint starts outside viewport")
    tx, ty, right, bottom = _rect(target, w, h)
    protected = [(tx,ty,right,bottom)]
    for r in obstacles:
        if len(protected) > 32:
            raise ValueError("Obstacle capacity exceeded")
        protected.append(_rect(r,w,h))
    boxes = [(x-hx-gap,y-hy-gap,r+hx+gap,b+hy+gap) for x,y,r,b in protected]
    def clear(a,b):
        return not any(_hits(a,b,box) for box in boxes)
    def free(p):
        return inside(p) and clear(p,p)
    if not free(start):
        return None
    cx, cy = (tx+right)/2, (ty+bottom)/2
    options = (("left", (tx-hx-gap-1,cy)), ("right", (right+hx+gap+1,cy)),
               ("above", (cx,ty-hy-gap-1)), ("below", (cx,bottom+hy+gap+1)))
    goals = [(side,p) for side,p in options if free(p)]
    if not goals:
        return None
    # Offset corners keep every segment outside closed expanded obstacles.
    corners = [(x,y) for l,t,r,b in boxes for x in (l-1,r+1) for y in (t-1,b+1)]
    nodes = list(dict.fromkeys([start] + [p for _,p in goals] + [p for p in corners if free(p)]))
    ends = {nodes.index(p):side for side,p in goals}
    distances = [math.inf]*len(nodes)
    distances[0] = 0.
    previous = {}
    queue = [(0.,0)]
    while queue:
        dist, i = heapq.heappop(queue)
        if dist != distances[i]:
            continue
        if i in ends:
            path = [nodes[i]]
            j = i
            while j in previous:
                j = previous[j]
                path.append(nodes[j])
            return StagingRoute(tuple(reversed(path)),ends[i],dist)
        for j,p in enumerate(nodes):
            if j == i:
                continue
            candidate = dist+math.dist(nodes[i],p)
            if candidate < distances[j] and clear(nodes[i],p):
                distances[j] = candidate
                previous[j] = i
                heapq.heappush(queue,(candidate,j))
    return None
