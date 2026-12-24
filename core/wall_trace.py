# SPDX-License-Identifier: GPL-3.0-or-later
"""The straight walls a modelled block is made of: axis, thickness, base,
top and openings of each, read off the block's own geometry.

The block is cut level by level, between every two heights where something
changes. A wall is a stretch where two parallel outlines of those cuts stand
a wall's thickness apart with solid between them and air on both sides;
where another wall meets it the air is missing, and the stretch goes on
through the meeting. Up the wall, the cells that are empty are its doors
and windows. What no stretch covers — a curve, a wedge — is left over, for
the caller to say so."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import shapely
from shapely.geometry import LineString, Polygon
from shapely.ops import polygonize, unary_union

#: Between these, two parallel faces are a wall's (metres).
THIN, THICK = 0.04, 0.60
#: Two heights, lines or points closer than this are one.
SAME = 1e-3
#: Emptiness from the floor up to here or more is a door, less is a step.
DOOR = 1.5
#: How far beside a face the air is looked for.
BESIDE = 4e-3


@dataclass(eq=False)
class Wall:
    a: np.ndarray                    # the axis, from a to b (x, y)
    b: np.ndarray
    thickness: float
    base: float
    top: float
    #: ``(middle along the axis, bottom over the base, width, height)``.
    openings: list = field(default_factory=list)
    #: How far beyond each end of the axis it still reaches: the corner it
    #: shares with the wall it meets.
    reach: list = field(default_factory=lambda: [0.0, 0.0])

    @property
    def length(self) -> float:
        return float(np.linalg.norm(self.b - self.a))

    @property
    def along(self) -> np.ndarray:
        return (self.b - self.a) / self.length

    @property
    def outline(self) -> Polygon:
        """Its footprint, corners included."""
        u = self.along
        start, end = self.reach
        n = np.array((-u[1], u[0])) * self.thickness / 2
        a, b = self.a - u * start, self.b + u * end
        return Polygon((a - n, b - n, b + n, a + n))


@dataclass
class Trace:
    walls: list
    #: The block's volume (m³), and what of it no wall covers.
    volume: float
    left: float
    #: ``[(z0, z1, polygon)]`` of the block, cut by cut, and of what is
    #: left of it.
    cuts: list
    pieces: list
    #: Whether it has slopes: the cuts say only roughly what is left there.
    sloped: bool = False


def trace(faces) -> Trace:
    """The walls of a block given as ``[(outer, holes)]``, each ring an
    (n, 3) array of world points in metres."""
    cuts = _cuts(faces)
    solid = [c for c in cuts if not c[2].is_empty]
    volume = sum(c[2].area * (c[1] - c[0]) for c in solid)
    if not solid:
        return Trace([], 0.0, 0.0, [], [])
    # A wall goes straight up: where the block slopes (a gable) it is left.
    slopes = [(o[:, 2].min(), o[:, 2].max()) for o, _h in faces
              if 0.02 < abs(_normal(o)[2]) < 0.9998]
    upright = [c for c in solid if not any(
        lo < (c[0] + c[1]) / 2 < hi for lo, hi in slopes)]
    walls = _heights(_runs(upright), upright) if upright else []
    _join(walls)
    left, pieces = 0.0, []
    for z0, z1, shape in solid:
        z = (z0 + z1) / 2
        cover = [w.outline.buffer(SAME, join_style="mitre")
                 for w in walls if w.base < z < w.top]
        rest = shape.difference(unary_union(cover)) if cover else shape
        # A sliver thinner than 1 cm is the drawing's own unevenness.
        rest = rest.buffer(-0.005).buffer(0.005, join_style="mitre")
        if not rest.is_empty:
            left += rest.area * (z1 - z0)
            pieces.append((z0, z1, rest))
    return Trace(walls, volume, left, solid, pieces, bool(slopes))


def _normal(ring) -> np.ndarray:
    n = np.cross(ring - ring[0], np.roll(ring, -1, 0) - ring[0]).sum(0)
    return n / (np.linalg.norm(n) or 1.0)


# ---- The cuts ----------------------------------------------------------------

def _distinct(values, tol: float = SAME) -> np.ndarray:
    values = np.sort(np.asarray(values, dtype=float))
    return values[np.concatenate(([True], np.diff(values) > tol))]


def _cuts(faces) -> list:
    """``(z0, z1, shape)`` between every two heights with a corner."""
    zs = _distinct(np.concatenate([o[:, 2] for o, _h in faces]))
    return [(z0, z1, _section(faces, (z0 + z1) / 2))
            for z0, z1 in zip(zs, zs[1:])]


def _section(faces, z: float):
    """What a level plane cuts, as polygons."""
    lines = []
    for outer, holes in faces:
        if outer[:, 2].min() > z or outer[:, 2].max() < z:
            continue
        points = []
        for ring in (outer, *holes):
            after = np.roll(ring, -1, 0)
            cross = (ring[:, 2] < z) != (after[:, 2] < z)
            p, q = ring[cross], after[cross]
            t = ((z - p[:, 2]) / (q[:, 2] - p[:, 2]))[:, None]
            points.append(p[:, :2] + (q[:, :2] - p[:, :2]) * t)
        points = np.concatenate(points)
        if len(points) < 2:
            continue
        way = np.ptp(points, axis=0)
        points = points[np.lexsort(points.T[[1, 0]] if way[0] >= way[1]
                                   else points.T)].round(4)
        lines += [LineString(points[k:k + 2])
                  for k in range(0, len(points) - 1, 2)
                  if np.abs(points[k] - points[k + 1]).max() > 1e-4]
    if not lines:
        return Polygon()
    net = unary_union(lines)
    # Solid is what an odd number of outlines closes in.
    rooms = []
    for cell in polygonize(net):
        p = cell.representative_point()
        ray = LineString(((p.x, p.y), (p.x + 1e5, p.y + 0.37e5)))
        if sum(ray.intersects(line) for line in lines) % 2:
            rooms.append(cell)
    return unary_union(rooms)


# ---- Stretches in plan -------------------------------------------------------

@dataclass
class _Run:
    u: np.ndarray                    # along, and across, the wall
    n: np.ndarray
    d0: float                        # its two faces, across
    d1: float
    stops: np.ndarray                # where its columns end, along
    own: np.ndarray                  # columns: air on both sides
    full: np.ndarray                 # (columns, cuts): solid between

    @property
    def length(self) -> float:
        return float(self.stops[-1] - self.stops[0])

    @property
    def shape(self) -> Polygon:
        s, e = self.stops[0], self.stops[-1]
        return Polygon([self.u * x + self.n * y for x, y in (
            (s, self.d0), (e, self.d0), (e, self.d1), (s, self.d1))])


def _outlines(cuts) -> np.ndarray:
    """Every straight piece of the cuts' outlines: ``x0 y0 x1 y1``."""
    out = []
    for _z0, _z1, shape in cuts:
        for poly in getattr(shape, "geoms", (shape,)):
            for ring in (poly.exterior, *poly.interiors):
                p = shapely.get_coordinates(ring.simplify(SAME / 2))
                out.append(np.hstack((p[:-1], p[1:])))
    return np.concatenate(out)


def _runs(cuts) -> list:
    lines = _outlines(cuts)
    way = lines[:, 2:] - lines[:, :2]
    long = np.linalg.norm(way, axis=1)
    lines, way = lines[long > SAME], way[long > SAME]
    angle = np.degrees(np.arctan2(way[:, 1], way[:, 0])) % 180.0
    angle[angle > 179.95] -= 180.0
    corners = np.concatenate((lines[:, :2], lines[:, 2:]))
    found = []
    for turn in _distinct(angle, 0.05):
        t = math.radians(turn)
        u, n = np.array((math.cos(t), math.sin(t))), np.array(
            (-math.sin(t), math.cos(t)))
        mine = lines[np.abs(angle - turn) < 0.06]
        across = _distinct((mine[:, :2] @ n + mine[:, 2:] @ n) / 2)
        stops = _distinct(corners @ u)
        for i, d0 in enumerate(across):
            for d1 in across[i + 1:]:
                if THIN <= d1 - d0 <= THICK:
                    found += _stretches(cuts, u, n, d0, d1, stops)
    # The longest first; one that lies in what is taken is no wall of its
    # own (the two ends of a short wall are parallel too).
    walls, taken = [], Polygon()
    for run in sorted(found, key=lambda r: -r.length):
        shape = run.shape
        if shape.difference(taken).area > 0.5 * shape.area:
            walls.append(run)
            taken = taken.union(shape)
    return walls


def _stretches(cuts, u, n, d0, d1, stops) -> list:
    middle = (stops[:-1] + stops[1:]) / 2
    depth = np.array((d0 - BESIDE, d0 + BESIDE, (d0 + d1) / 2, d1 - BESIDE,
                      d1 + BESIDE))
    at = (middle[:, None, None] * u + depth[None, :, None] * n).reshape(-1, 2)
    solid = np.stack([shapely.contains_xy(shape, at[:, 0], at[:, 1]).reshape(
        -1, 5) for _z0, _z1, shape in cuts], axis=2)
    full = solid[:, 1] & solid[:, 2] & solid[:, 3]
    own = (full & ~solid[:, 0] & ~solid[:, 4]).any(1)
    out, k = [], 0
    while k < len(middle):
        if not own[k]:
            k += 1
            continue
        end = last = k
        while end < len(middle) and full[end].any() and (
                own[end] or stops[end + 1] - stops[last + 1] <= THICK):
            last = end if own[end] else last
            end += 1
        out.append(_Run(u, n, d0, d1, stops[k:last + 2], own[k:last + 1],
                        full[k:last + 1]))
        k = last + 1
    return [r for r in out if r.length > r.d1 - r.d0]


# ---- Heights and openings ----------------------------------------------------

def _heights(runs, cuts) -> list:
    """The runs as walls: parted where the base or the top changes, with
    their openings."""
    low = np.array([c[0] for c in cuts])
    high = np.array([c[1] for c in cuts])
    walls = []
    for run in runs:
        spans = []
        for full, own in zip(run.full, run.own):
            k = np.flatnonzero(full)
            spans.append((low[k[0]], high[k[-1]]) if own else None)
        # Where another wall meets it, it is as beside there.
        for k in range(1, len(spans)):
            spans[k] = spans[k] or spans[k - 1]
        # Over a door the wall begins at the lintel; it is the same wall.
        lowest: dict = {}
        for z0, z1 in spans:
            lowest[z1] = min(z0, lowest.get(z1, z0))
        spans = [(lowest[z1] if z0 - lowest[z1] >= DOOR else z0, z1)
                 for z0, z1 in spans]
        start = 0
        for k in range(1, len(spans) + 1):
            if k < len(spans) and spans[k] == spans[start]:
                continue
            walls.append(_wall(run, start, k, *spans[start], low, high))
            start = k
    return walls


def _wall(run, first, last, base, top, low, high) -> Wall:
    s0, s1 = run.stops[first], run.stops[last]
    mid = (run.d0 + run.d1) / 2
    wall = Wall(run.u * s0 + run.n * mid, run.u * s1 + run.n * mid,
                float(run.d1 - run.d0), float(base), float(top))
    # The empty cells, column by column; the same hole in the next column
    # is the same opening.
    growing: list = []
    for k in range(first, last):
        holes = []
        if run.own[k]:
            empty = ~run.full[k] & (low >= base - SAME) & (high <= top + SAME)
            at = np.flatnonzero(empty)
            for part in np.split(at, np.flatnonzero(np.diff(at) > 1) + 1):
                if len(part):
                    holes.append((low[part[0]], high[part[-1]]))
        still = []
        for z0, z1 in holes:
            was = next((g for g in growing if g[2:] == [z0, z1]), None)
            if was is None:
                was = [run.stops[k], None, z0, z1]
            else:
                growing.remove(was)
            was[1] = run.stops[k + 1]
            still.append(was)
        wall.openings += [_opening(g, s0, base) for g in growing]
        growing = still
    wall.openings += [_opening(g, s0, base) for g in growing]
    return wall


def _opening(hole, start, base) -> tuple:
    s0, s1, z0, z1 = map(float, hole)
    return ((s0 + s1) / 2 - float(start), z0 - float(base), s1 - s0, z1 - z0)


# ---- Corners -----------------------------------------------------------------

def _join(walls) -> None:
    """Take each end to the axis of the wall it meets, as walls are
    drawn."""
    ends = []
    for i, w in enumerate(walls):
        for side, p, out in ((0, w.a, -w.along), (1, w.b, w.along)):
            best = None
            for j, other in enumerate(walls):
                v = other.along
                cross = out[0] * v[1] - out[1] * v[0]
                if j == i or abs(cross) < 0.05 or (
                        other.top <= w.base or other.base >= w.top):
                    continue
                q = other.a - p
                go = (q[0] * v[1] - q[1] * v[0]) / cross
                on = (q[0] * out[1] - q[1] * out[0]) / cross
                slack = (w.thickness + other.thickness) / 2 / abs(cross) + 0.02
                if (-SAME <= go <= other.thickness / 2 / abs(cross)
                        + w.thickness / 2 + 0.02
                        and -slack <= on <= other.length + slack
                        and (best is None or go < best[0])):
                    best = (go, other.thickness / 2 / abs(cross))
            if best:
                ends.append((i, side, p + out * best[0], best))
    for i, side, p, (go, beyond) in ends:
        w = walls[i]
        if side == 0:
            w.openings = [(m + go, *rest) for m, *rest in w.openings]
            w.a = p
        else:
            w.b = p
        w.reach[side] = beyond
