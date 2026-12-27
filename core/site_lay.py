# SPDX-License-Identifier: GPL-3.0-or-later
"""Works laid into the ground, the geometry: the triangles of a terrain as
arrays, a region cut out of them along its outline and other triangles put in
its place that meet the ground corner to corner. Only what the outline crosses
is cut: the rest of the ground stays as it was drawn and painted."""
from __future__ import annotations

import numpy as np
import shapely

from core import civil

#: Two places closer than this in plan (metres) are one.
NEAR = 1e-6


class Soup:
    """Triangles ``(N, 3, 3)`` and what each belongs to (a number)."""

    def __init__(self, tris, owner) -> None:
        self.tris = np.asarray(tris, dtype=np.float64).reshape(-1, 3, 3)
        self.owner = np.asarray(owner, dtype=np.int64).reshape(-1)

    def plus(self, tris, owner) -> "Soup":
        return Soup(np.concatenate([self.tris, np.reshape(tris, (-1, 3, 3))]),
                    np.concatenate([self.owner, np.reshape(owner, -1)]))

    def indexed(self):
        """``(points, tris)``: each place once."""
        flat = self.tris.reshape(-1, 3).round(5)
        points, where = np.unique(flat, axis=0, return_inverse=True)
        return points, where.reshape(-1, 3)


def triangles_of(mesh) -> tuple:
    """``(tris (N, 3, 3), the index of the face each is of)``."""
    place = {id(v): k for k, v in enumerate(mesh.vertices)}
    points = np.array([v.position.toTuple() for v in mesh.vertices],
                      dtype=np.float64).reshape(-1, 3)
    plain = [k for k, f in enumerate(mesh.faces)
             if len(f.loop) == 3 and not f.hole_loops]
    tris = [points[np.array([place[id(v)] for k in plain
                             for v in mesh.faces[k].loop],
                            dtype=np.int64)].reshape(-1, 3, 3)]
    face = list(plain)
    if len(plain) < len(mesh.faces):
        easy = set(plain)
        for k, f in enumerate(mesh.faces):
            if k in easy:
                continue
            more = [[p.toTuple() for p in t] for t in f.triangulate()]
            tris.append(np.array(more, dtype=np.float64).reshape(-1, 3, 3))
            face += [k] * len(more)
    return np.concatenate(tris), np.array(face, dtype=np.int64)


def on_planes(tris, xy) -> np.ndarray:
    """The height of each of ``xy`` on the plane of its triangle."""
    a = tris[:, 0]
    (ux, uy, uz), (vx, vy, vz) = ((tris[:, k] - a).T for k in (1, 2))
    nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    flat = np.abs(nz) < 1e-12
    high = a[:, 2] - (nx * (xy[:, 0] - a[:, 0]) + ny * (
        xy[:, 1] - a[:, 1])) / np.where(flat, 1.0, nz)
    return np.where(flat, tris[:, :, 2].mean(1), high)


def facing_up(tris) -> np.ndarray:
    """The triangles, each seen from above counter-clockwise."""
    ab, ac = tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
    down = ab[:, 0] * ac[:, 1] - ab[:, 1] * ac[:, 0] < 0
    tris[down] = tris[down][:, ::-1]
    return tris


def cut(soup: Soup, region) -> tuple:
    """``(what is left of the soup outside region, its points on the outline
    of the region)``."""
    x0, y0, x1, y1 = region.bounds
    low, high = soup.tris[:, :, :2].min(1), soup.tris[:, :, :2].max(1)
    near = np.flatnonzero((high[:, 0] >= x0 - NEAR) & (low[:, 0] <= x1 + NEAR)
                          & (high[:, 1] >= y0 - NEAR)
                          & (low[:, 1] <= y1 + NEAR))
    keep = np.ones(len(soup.tris), dtype=bool)
    new, owner = [], []
    if len(near):
        shapely.prepare(region)
        # (the sides of a wall have no plan: where their middle is, they are)
        plan = shapely.polygons(soup.tris[near][:, :, :2])
        flat = shapely.area(plan) < 1e-9
        gone = shapely.covers(region, plan)
        middle = shapely.points(soup.tris[near][:, :, :2].mean(1))
        gone[flat] = shapely.contains(region, middle[flat])
        crossed = np.flatnonzero(~gone & ~flat & shapely.intersects(
            region, plan) & ~shapely.touches(region, plan))
        keep[near[gone]] = False
        keep[near[crossed]] = False
        left = shapely.difference(plan[crossed], region)
        pieces, of = shapely.get_parts(left, return_index=True)
        good = (shapely.get_type_id(pieces) == 3) & (
            shapely.area(pieces) > 1e-8)
        pieces, of = pieces[good], of[good]
        cuts, piece = shapely.get_parts(
            shapely.constrained_delaunay_triangles(pieces),
            return_index=True)
        if len(cuts):
            rows = near[crossed][of[piece]]
            xy = shapely.get_coordinates(cuts).reshape(-1, 4, 2)[:, :3]
            z = on_planes(np.repeat(soup.tris[rows], 3, 0),
                          xy.reshape(-1, 2))
            new = np.concatenate([xy, z.reshape(-1, 3, 1)], 2)
            owner = soup.owner[rows]
    out = Soup(soup.tris[keep], soup.owner[keep])
    if len(new):
        new = facing_up(new)
        out = out.plus(new, owner)
    points = np.concatenate([soup.tris[near][keep[near]].reshape(-1, 3),
                             np.reshape(new, (-1, 3))])
    if len(points):
        far = shapely.distance(region.boundary, shapely.points(points[:, :2]))
        points = points[far < 1e-5]
    return out, points


def _rings(region) -> list:
    out = []
    for part in shapely.get_parts(region):
        if part.geom_type == "Polygon":
            out += [part.exterior, *part.interiors]
    return out


def outline(region, points, else_z) -> list:
    """The rings of ``region`` in space: every one of ``points`` on them, at
    its height, and their own corners (``else_z(x, y)`` where the ground does
    not reach)."""
    out = []
    at = shapely.points(points[:, :2]) if len(points) else np.empty(0)
    for ring in _rings(region):
        corners = shapely.get_coordinates(ring)[:-1]
        where = shapely.line_locate_point(ring, shapely.points(corners))
        where[0] = 0.0
        rows = []
        if len(points):
            on = np.flatnonzero(shapely.distance(ring, at) < 1e-5)
            along = shapely.line_locate_point(ring, at[on])
            rows = [(s, *points[k]) for s, k in zip(along, on)]
        known = np.array([r[0] for r in rows])
        for s, (x, y) in zip(where, corners):
            if len(known) and (np.abs(known - s).min() < 1e-4 or (
                    s < 1e-9 and ring.length - known.max() < 1e-4)):
                continue
            rows.append((s, x, y, else_z(x, y)))
        rows.sort(key=lambda r: r[0])
        line = []
        for _s, x, y, z in rows:
            if not line or np.hypot(x - line[-1][0], y - line[-1][1]) > 2e-4:
                line.append((x, y, z))
        if len(line) > 2:
            if np.hypot(line[0][0] - line[-1][0],
                        line[0][1] - line[-1][1]) < 2e-4:
                line.pop()
            out.append([*line, line[0]])
    return out


def _clipped(lines, region) -> list:
    """The stretches of the ``lines`` (in space) inside ``region``."""
    out = []
    shapely.prepare(region)
    for line in lines:
        if len(line) < 2:
            continue
        shape = shapely.linestrings(np.asarray(line, dtype=np.float64))
        if shapely.covers(region, shape):
            out.append(np.asarray(line))
            continue
        for piece in shapely.get_parts(shapely.intersection(shape, region)):
            if piece.geom_type == "LineString" and piece.length > 1e-4:
                out.append(shapely.get_coordinates(piece, include_z=True))
    return out


#: What was filled before, by what it was filled with: a road that did not
#: change is not worked out again.
_FILLED: dict = {}


def fill(region, rings, points, lines) -> np.ndarray:
    """The triangles over ``region`` through its ``rings``, the ``points``
    and along the ``lines``."""
    name = hash((shapely.to_wkb(region), np.concatenate(
        [np.asarray(r, float).round(6) for r in rings]).tobytes(),
        np.asarray(points, float).tobytes(), *(
            np.asarray(line, float).tobytes() for line in lines)))
    if name not in _FILLED:
        if len(_FILLED) > 400:
            _FILLED.clear()
        _FILLED[name] = _filled(region, rings, points, lines)
    return _FILLED[name].copy()


def _filled(region, rings, points, lines) -> np.ndarray:
    inner = _clipped(lines, region)
    pts = np.asarray(points, dtype=np.float64).reshape(-1, 3)
    if len(pts):
        pts = pts[shapely.contains_properly(
            region, shapely.points(pts[:, :2]))]
    made = civil.call(
        "mesh", points=pts.tolist(),
        lines=[*rings, *(np.asarray(line).tolist() for line in inner)])
    if not made["tris"]:
        return np.empty((0, 3, 3))
    points, index = np.array(made["pts"]), np.array(made["tris"])
    return facing_up(points[index][_inside(region, rings, points, index)])


def _inside(region, rings, points, index) -> np.ndarray:
    """Which of the triangles are in the ``region``. One so thin that its
    middle does not say is on the side of what is across its longest edge,
    unless that edge is of the outline itself."""
    tris = points[index]
    inside = shapely.contains(region, shapely.points(tris[:, :, :2].mean(1)))
    side = np.linalg.norm(np.roll(tris, -1, 1)[:, :, :2] - tris[:, :, :2],
                          axis=2)
    ab, ac = (tris[:, k, :2] - tris[:, 0, :2] for k in (1, 2))
    double = np.abs(ab[:, 0] * ac[:, 1] - ab[:, 1] * ac[:, 0])
    thin = np.flatnonzero(double / np.maximum(side.max(1), 1e-12) < 1e-4)
    if not len(thin):
        return inside
    across: dict = {}
    for n, corners in enumerate(index.tolist()):
        for k in range(3):
            pair = corners[k], corners[(k + 1) % 3]
            across.setdefault((min(pair), max(pair)), []).append(n)
    edge = {frozenset((_place(a), _place(b)))
            for ring in rings for a, b in zip(ring, ring[1:])}
    todo = {int(n): None for n in thin}
    for _round in range(6):
        for n in [n for n, said in todo.items() if said is None]:
            k = int(side[n].argmax())
            a, b = int(index[n, k]), int(index[n, (k + 1) % 3])
            if frozenset((_place(points[a]), _place(points[b]))) in edge:
                todo[n] = True
                continue
            other = [m for m in across[min(a, b), max(a, b)] if m != n]
            if not other:
                todo[n] = False
            elif other[0] not in todo:
                todo[n] = bool(inside[other[0]])
            else:
                todo[n] = todo[other[0]]
    for n, said in todo.items():
        inside[n] = bool(said)
    return inside


def _place(p) -> tuple:
    return round(float(p[0]) * 1e4), round(float(p[1]) * 1e4)


def lay(soup: Soup, region, points, lines, owner_of) -> Soup:
    """``region`` of the soup made again with the ``points`` and ``lines`` of
    a work: ``owner_of(middles)`` says whose each new triangle is."""
    region = shapely.make_valid(region)
    if region.is_empty or region.area < 1e-6:
        return soup
    rest, edge = cut(soup, region)
    known = np.asarray([p for line in lines for p in line] or points,
                       dtype=np.float64).reshape(-1, 3)

    def else_z(x, y):
        if len(edge):
            return edge[np.hypot(edge[:, 0] - x, edge[:, 1] - y).argmin(), 2]
        return known[np.hypot(known[:, 0] - x, known[:, 1] - y).argmin(), 2]
    tris = fill(region, outline(region, edge, else_z), points, lines)
    if not len(tris):
        return soup
    return rest.plus(tris, owner_of(tris.mean(1)))
