# SPDX-License-Identifier: GPL-3.0-or-later
"""The shapes the studies are drawn with, as triangles ``(N, 3, 3)`` seen from
outside, and what they are painted with."""
from __future__ import annotations

import math
from functools import lru_cache

import numpy as np
import shapely

from core.i18n import tr


@lru_cache(maxsize=None)
def _texture(file: str) -> str:
    from core.paths import app_root
    return str(app_root() / "resources" / "textures" / "library" / file)


def paint(name: str, color=(1.0, 1.0, 1.0), file: str = "", size=1.5,
          opacity: float = 1.0) -> dict:
    out = {"color": tuple(color), "mat": tr(name)}
    if file:
        out["texture"] = {"path": _texture(file), "sw": size, "sh": size}
    if opacity < 1:
        out["opacity"] = opacity
    return out


def concrete() -> dict:
    return paint("Concrete", file="concrete/concrete_smooth.png")


def asphalt() -> dict:
    return paint("Asphalt", file="ground/asphalt.png")


def grass() -> dict:
    return paint("Grass", file="ground/grass_lawn.png")


def gravel() -> dict:
    return paint("Gravel", file="ground/gravel.png")


def water(opacity: float = 0.6) -> dict:
    return paint("Water", (0.24, 0.52, 0.78), opacity=opacity)


def steel() -> dict:
    return paint("Steel", (0.55, 0.57, 0.60))


def white() -> dict:
    return paint("Road paint, white", (0.95, 0.95, 0.95))


def _joined(rows):
    return np.concatenate(rows) if rows else np.empty((0, 3, 3))


def flat(shape, z) -> np.ndarray:
    """A plan area at a height, a number or ``z(x, y)``, seen from above."""
    from core.site_lay import facing_up
    parts = [p for p in shapely.get_parts(shapely.make_valid(shape))
             if p.geom_type == "Polygon" and p.area > 1e-8]
    if not parts:
        return np.empty((0, 3, 3))
    cuts = shapely.get_parts(shapely.constrained_delaunay_triangles(
        shapely.GeometryCollection(parts)))
    xy = shapely.get_coordinates(cuts).reshape(-1, 4, 2)[:, :3]
    high = (np.array([z(*p) for p in xy.reshape(-1, 2)]).reshape(-1, 3)
            if callable(z) else np.full(xy.shape[:2], float(z)))
    return facing_up(np.concatenate([xy, high[:, :, None]], 2))


def prism(shape, low: float, high: float) -> np.ndarray:
    """A plan area raised from ``low`` to ``high``."""
    top = flat(shape, high)
    rows = [top, (top - (0, 0, high - low))[:, ::-1]]
    for part in shapely.get_parts(shape):
        if part.geom_type != "Polygon":
            continue
        part = shapely.geometry.polygon.orient(part)
        for ring in (part.exterior, *part.interiors):
            p = np.array(ring.coords)[:, :2]
            for (ax, ay), (bx, by) in zip(p, p[1:]):
                a, b = (ax, ay, low), (bx, by, low)
                c, d = (bx, by, high), (ax, ay, high)
                rows.append(np.array([[a, b, c], [a, c, d]], float))
    return _joined(rows)


def rectangle(x, y, long, wide, way: float = 0.0) -> shapely.Polygon:
    """A rectangle round ``(x, y)``, ``long`` along ``way`` (radians)."""
    c, s = math.cos(way), math.sin(way)
    return shapely.Polygon([
        (x + u * c - v * s, y + u * s + v * c) for u, v in (
            (-long / 2, -wide / 2), (long / 2, -wide / 2),
            (long / 2, wide / 2), (-long / 2, wide / 2))])


def box(x, y, low, high, long, wide, way: float = 0.0) -> np.ndarray:
    return prism(rectangle(x, y, long, wide, way), low, high)


def cylinder(x, y, low, high, radius, sides: int = 16,
             top: float | None = None) -> np.ndarray:
    """An upright cylinder; with ``top`` its radius there, a cone."""
    a = np.arange(sides) * math.tau / sides
    ring = np.column_stack([np.cos(a), np.sin(a)])
    top = radius if top is None else top
    low_r = np.column_stack([ring * radius + (x, y), np.full(sides, low)])
    high_r = np.column_stack([ring * top + (x, y), np.full(sides, high)])
    rows = []
    for k in range(sides):
        j = (k + 1) % sides
        rows += [[low_r[k], low_r[j], high_r[j]],
                 [low_r[k], high_r[j], high_r[k]],
                 [(x, y, high), high_r[k], high_r[j]],
                 [(x, y, low), low_r[j], low_r[k]]]
    return np.array(rows, float)


def tube(points, radius: float, sides: int = 10) -> np.ndarray:
    """A round bar along ``points``."""
    p = np.asarray(points, float)
    p = p[np.r_[True, np.linalg.norm(np.diff(p, axis=0), axis=1) > 1e-6]]
    if len(p) < 2:
        return np.empty((0, 3, 3))
    way = np.gradient(p, axis=0) if len(p) > 2 else np.repeat(
        p[1:] - p[:1], 2, 0)
    way /= np.linalg.norm(way, axis=1)[:, None]
    up = np.where(np.abs(way[:, 2:3]) > 0.95, (1.0, 0, 0), (0, 0, 1.0))
    one = np.cross(way, up)
    one /= np.linalg.norm(one, axis=1)[:, None]
    two = np.cross(one, way)
    a = np.arange(sides) * math.tau / sides
    rings = (p[:, None] + radius * (np.cos(a)[None, :, None] * one[:, None]
                                    + np.sin(a)[None, :, None]
                                    * two[:, None]))
    rows = []
    for r, s in zip(rings, rings[1:]):
        for k in range(sides):
            j = (k + 1) % sides
            rows += [[r[k], s[j], r[j]], [r[k], s[k], s[j]]]
    for ring, spot, back in ((rings[0], p[0], False),
                             (rings[-1], p[-1], True)):
        for k in range(sides):
            j = (k + 1) % sides
            rows.append([spot, ring[j], ring[k]] if back else
                        [spot, ring[k], ring[j]])
    # (the turn of ``one`` and ``two`` decides which side is out)
    out = np.array(rows, float)
    n = np.cross(out[0, 1] - out[0, 0], out[0, 2] - out[0, 0])
    return out if np.dot(n, out[0].mean(0) - p[:2].mean(0)) > 0 \
        else out[:, ::-1]


def band(points, wide: float, above: float = 0.0) -> np.ndarray:
    """A flat ribbon along ``points``, ``wide`` across."""
    p = np.asarray(points, float)
    if len(p) < 2:
        return np.empty((0, 3, 3))
    way = np.gradient(p[:, :2], axis=0)
    way /= np.maximum(np.linalg.norm(way, axis=1), 1e-9)[:, None]
    side = np.column_stack([-way[:, 1], way[:, 0],
                            np.zeros(len(p))]) * wide / 2
    return between(p + side + (0, 0, above), p - side + (0, 0, above))


def between(left, right) -> np.ndarray:
    """The surface between two lines of as many points, seen from above when
    ``left`` is at the left."""
    left, right = np.asarray(left, float), np.asarray(right, float)
    a, b, c, d = left[:-1], right[:-1], right[1:], left[1:]
    return np.concatenate([np.stack([a, b, c], 1), np.stack([a, c, d], 1)])


def draped(on, shape, above: float = 0.05) -> np.ndarray:
    """A plan area lying on the ground."""
    from core import roads
    from core.site_lay import facing_up, on_planes
    tris, _owner = roads.built(on.terrain)
    plan = shapely.polygons(tris[:, :, :2])
    shapely.prepare(shape)
    near = np.flatnonzero(shapely.intersects(shape, plan))
    whole = shapely.covers(shape, plan[near])
    rows = [tris[near[whole]]]
    cutted = near[~whole]
    if len(cutted):
        pieces, of = shapely.get_parts(shapely.intersection(
            plan[cutted], shape), return_index=True)
        good = (shapely.get_type_id(pieces) == 3) & (
            shapely.area(pieces) > 1e-8)
        pieces, of = pieces[good], of[good]
        cuts, piece = shapely.get_parts(
            shapely.constrained_delaunay_triangles(pieces),
            return_index=True)
        if len(cuts):
            xy = shapely.get_coordinates(cuts).reshape(-1, 4, 2)[:, :3]
            z = on_planes(np.repeat(tris[cutted[of[piece]]], 3, 0),
                          xy.reshape(-1, 2))
            rows.append(facing_up(np.concatenate(
                [xy, z.reshape(-1, 3, 1)], 2)))
    return _joined(rows) + (0, 0, above)


def dense(points, step: float = 1.5, closed: bool = False) -> list:
    """``points`` in plan with one at least every ``step``."""
    pts = [tuple(map(float, p[:2])) for p in points]
    if closed:
        pts.append(pts[0])
    out = pts[:1]
    for a, b in zip(pts, pts[1:]):
        n = max(1, math.ceil(math.dist(a, b) / step))
        out += [(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n)
                for k in range(1, n + 1)]
    return out


def on_ground(on, points, above: float = 0.05, step: float = 1.5,
              closed: bool = False) -> list:
    """A line lying on the ground."""
    spots = dense(points, step, closed)
    return [(x, y, z + above) for (x, y), z in zip(spots, on.heights(spots))]


def arrow(x, y, z, way: float, size: float) -> np.ndarray:
    """A flat arrow head pointing along ``way``."""
    c, s = math.cos(way), math.sin(way)
    return np.array([[(x + c * size, y + s * size, z),
                      (x - c * size * .5 - s * size * .5,
                       y - s * size * .5 + c * size * .5, z),
                      (x - c * size * .5 + s * size * .5,
                       y - s * size * .5 - c * size * .5, z)]], float)
