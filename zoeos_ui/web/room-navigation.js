(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.ZoeRoomNavigation = factory();
}(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  // A conservative circular footprint is represented by rectangle inflation.
  // Boundaries are closed for the room and open for obstacle collision: exact
  // contact is safe, but no part of a segment may enter an inflated interior.
  var BOUNDS = Object.freeze({ xMin: 0.1, xMax: 0.9, depthMin: 0.04, depthMax: 0.88 });
  var DEFAULT_RADIUS = 0.025;

  function finite(value) { return typeof value === 'number' && Number.isFinite(value); }
  function point(value, name) {
    if (!value || Array.isArray(value) || !finite(value.x) || !finite(value.depth)) {
      throw new TypeError(name + ' must contain finite x and depth coordinates');
    }
    return { x: value.x, depth: value.depth };
  }

  function scene(obstacles, radius) {
    if (obstacles === undefined) obstacles = [];
    if (radius === undefined) radius = DEFAULT_RADIUS;
    if (!finite(radius) || radius < 0) throw new TypeError('radius must be finite and nonnegative');
    if (!Array.isArray(obstacles) || obstacles.length > 16) {
      throw new TypeError('obstacles must be an array of at most 16 rectangles');
    }
    var ids = new Set();
    var rectangles = obstacles.map(function (obstacle) {
      if (!obstacle || typeof obstacle.id !== 'string' || !obstacle.id.trim() || ids.has(obstacle.id)) {
        throw new TypeError('obstacles require unique nonempty string IDs');
      }
      ids.add(obstacle.id);
      var values = [obstacle.x1, obstacle.depth1, obstacle.x2, obstacle.depth2];
      if (!values.every(function (value) { return finite(value) && value >= 0 && value <= 1; }) ||
          obstacle.x1 > obstacle.x2 || obstacle.depth1 > obstacle.depth2) {
        throw new TypeError('obstacle coordinates must be finite, normalized, and ordered');
      }
      return {
        x1: obstacle.x1 - radius, x2: obstacle.x2 + radius,
        depth1: obstacle.depth1 - radius, depth2: obstacle.depth2 + radius
      };
    });
    var bounds = {
      x1: BOUNDS.xMin + radius, x2: BOUNDS.xMax - radius,
      depth1: BOUNDS.depthMin + radius, depth2: BOUNDS.depthMax - radius
    };
    return { bounds: bounds, rectangles: rectangles };
  }

  function insideRoom(p, bounds) {
    return p.x >= bounds.x1 && p.x <= bounds.x2 && p.depth >= bounds.depth1 && p.depth <= bounds.depth2;
  }
  function insideRectangle(p, rectangle) {
    return p.x > rectangle.x1 && p.x < rectangle.x2 &&
      p.depth > rectangle.depth1 && p.depth < rectangle.depth2;
  }
  function clearPoint(p, geometry) {
    return insideRoom(p, geometry.bounds) && !geometry.rectangles.some(function (rectangle) {
      return insideRectangle(p, rectangle);
    });
  }

  // Intersect the open parameter intervals where each coordinate is strictly
  // inside a rectangle. Empty or single-point intersections merely touch it.
  function entersRectangle(start, end, rectangle) {
    if (rectangle.x1 === rectangle.x2 || rectangle.depth1 === rectangle.depth2) return false;
    var low = 0, high = 1;
    var axes = [
      [start.x, end.x - start.x, rectangle.x1, rectangle.x2],
      [start.depth, end.depth - start.depth, rectangle.depth1, rectangle.depth2]
    ];
    for (var i = 0; i < axes.length; i++) {
      var axis = axes[i], origin = axis[0], delta = axis[1];
      if (delta === 0) {
        if (origin <= axis[2] || origin >= axis[3]) return false;
      } else {
        var t1 = (axis[2] - origin) / delta;
        var t2 = (axis[3] - origin) / delta;
        low = Math.max(low, Math.min(t1, t2));
        high = Math.min(high, Math.max(t1, t2));
        if (low >= high) return false;
      }
    }
    return low < high;
  }

  function clearSegment(start, end, geometry) {
    // The inset room is convex, so checking both endpoints contains the segment.
    if (!clearPoint(start, geometry) || !clearPoint(end, geometry)) return false;
    return !geometry.rectangles.some(function (rectangle) { return entersRectangle(start, end, rectangle); });
  }

  function isPointClear(value, obstacles, radius) {
    var p = point(value, 'point');
    return clearPoint(p, scene(obstacles, radius));
  }
  function segmentClear(start, end, obstacles, radius) {
    start = point(start, 'start');
    end = point(end, 'end');
    return clearSegment(start, end, scene(obstacles, radius));
  }
  function distance(a, b) { return Math.hypot(a.x - b.x, a.depth - b.depth); }
  function blocked(reason) { return { status: 'blocked', reason: reason, path: [], length: 0 }; }

  function planRoute(options) {
    if (!options || typeof options !== 'object' || Array.isArray(options)) throw new TypeError('route options are required');
    var start = point(options.start, 'start');
    var goal = point(options.goal, 'goal');
    var geometry = scene(options.obstacles, options.radius);
    var bounds = geometry.bounds;
    if (bounds.x1 > bounds.x2 || bounds.depth1 > bounds.depth2) return blocked('room-too-small');
    if (!insideRoom(start, bounds)) return blocked('start-outside');
    if (!insideRoom(goal, bounds)) return blocked('goal-outside');
    if (!clearPoint(start, geometry)) return blocked('start-blocked');
    if (!clearPoint(goal, geometry)) return blocked('goal-blocked');
    if (start.x === goal.x && start.depth === goal.depth) {
      return { status: 'ready', reason: 'clear', path: [start], length: 0 };
    }
    if (clearSegment(start, goal, geometry)) {
      return { status: 'ready', reason: 'clear', path: [start, goal], length: distance(start, goal) };
    }

    var nodes = [start, goal];
    var keys = new Set([start.x + ',' + start.depth, goal.x + ',' + goal.depth]);
    function add(x, depth) {
      var p = { x: x, depth: depth }, key = x + ',' + depth;
      if (!keys.has(key) && clearPoint(p, geometry)) { keys.add(key); nodes.push(p); }
    }
    function corners(rectangle) {
      add(rectangle.x1, rectangle.depth1);
      add(rectangle.x1, rectangle.depth2);
      add(rectangle.x2, rectangle.depth1);
      add(rectangle.x2, rectangle.depth2);
    }
    function intersection(a, b) {
      var overlap = {
        x1: Math.max(a.x1, b.x1), x2: Math.min(a.x2, b.x2),
        depth1: Math.max(a.depth1, b.depth1), depth2: Math.min(a.depth2, b.depth2)
      };
      if (overlap.x1 <= overlap.x2 && overlap.depth1 <= overlap.depth2) corners(overlap);
    }
    corners(bounds);
    geometry.rectangles.forEach(function (rectangle, i) {
      corners(rectangle);
      intersection(rectangle, bounds);
      // Overlap intersections capture exposed union vertices, including seams
      // and duplicate corners, without assuming the panels are disjoint.
      for (var j = 0; j < i; j++) intersection(rectangle, geometry.rectangles[j]);
    });

    // Stabilize tie breaking independently of the caller's obstacle ordering.
    var extra = nodes.slice(2).sort(function (a, b) { return a.x - b.x || a.depth - b.depth; });
    nodes = nodes.slice(0, 2).concat(extra);
    var lengths = nodes.map(function () { return Infinity; });
    var previous = nodes.map(function () { return -1; });
    var visited = nodes.map(function () { return false; });
    lengths[0] = 0;
    for (var iteration = 0; iteration < nodes.length; iteration++) {
      var current = -1;
      for (var n = 0; n < nodes.length; n++) {
        if (!visited[n] && (current === -1 || lengths[n] < lengths[current])) current = n;
      }
      if (current === -1 || lengths[current] === Infinity) return blocked('no-route');
      if (current === 1) break;
      visited[current] = true;
      for (var next = 0; next < nodes.length; next++) {
        if (visited[next] || next === current) continue;
        var length = lengths[current] + distance(nodes[current], nodes[next]);
        if (length < lengths[next] && clearSegment(nodes[current], nodes[next], geometry)) {
          lengths[next] = length;
          previous[next] = current;
        }
      }
    }
    if (!Number.isFinite(lengths[1])) return blocked('no-route');
    var path = [];
    for (var index = 1; index !== -1; index = previous[index]) path.push(nodes[index]);
    path.reverse();
    return { status: 'ready', reason: 'detour', path: path, length: lengths[1] };
  }

  return { BOUNDS: BOUNDS, planRoute: planRoute, segmentClear: segmentClear, isPointClear: isPointClear };
}));
