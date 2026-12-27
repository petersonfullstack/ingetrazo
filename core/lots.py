# SPDX-License-Identifier: GPL-3.0-or-later
"""Lots (Topography ▸ Lots): a block of a terrain — what the roads round it
leave, or an outline — divided by the width of a front and a depth into
numbered lots, each with its area and its sides. A block is a group nested in
the terrain's group; its lines lie on the ground and follow it."""
from __future__ import annotations

import copy
import math

import numpy as np
import shapely

from core import civil
from core.history import Command, CommandRejected
from core.i18n import tr

KEY = "lots"
#: How far over the ground the lines are, so that they are seen.
ABOVE = 0.04
NEW = {"front": 10.0, "deep": 25.0, "first": 1, "prefix": ""}
#: What is left at the end of a row makes a lot of its own from this share of
#: a front on; less than that goes to the last one.
LEAST = 0.6


def is_block(group) -> bool:
    ext = getattr(group, "ext", None)
    return isinstance(ext, dict) and isinstance(ext.get(KEY), dict)


def blocks_of(terrain) -> list:
    return [c for c in getattr(terrain, "children", None) or ()
            if is_block(c)]


def data(block) -> dict:
    return {**NEW, **block.ext[KEY]}


# ---- Dividing ----------------------------------------------------------------

def _longest(outline: shapely.Polygon) -> float:
    """The direction of its longest side; short ones in a line count as
    one (a rounded corner has no long side)."""
    ring = np.array(shapely.simplify(outline, 0.25).exterior.coords)
    sides = np.diff(ring, axis=0)
    k = int(np.hypot(*sides.T).argmax())
    return math.atan2(sides[k][1], sides[k][0])


def divided(outline, front: float, deep: float) -> list:
    """The lots of the ``outline`` (points in plan) as outlines: rows along
    its longest side, one or two back to back by the depth, numbered up one
    side and back down the other."""
    whole = shapely.make_valid(shapely.Polygon(outline))
    if whole.is_empty or front <= 0 or deep <= 0:
        return []
    way = _longest(max(shapely.get_parts(whole), key=lambda p: p.area))
    middle = whole.centroid
    flat = shapely.affinity.rotate(whole, -way, origin=middle,
                                   use_radians=True)
    x0, y0, x1, y1 = flat.bounds
    rows = 2 if (y1 - y0) >= 1.5 * deep else 1
    high = (y1 - y0) / rows
    out = []
    for r in range(rows):
        band = shapely.intersection(flat, shapely.box(
            x0 - 1, y0 + r * high, x1 + 1, y0 + (r + 1) * high))
        a, _b, c, _d = band.bounds
        count = max(1, int((c - a) / front + 1e-6))
        rest = (c - a) - count * front
        cuts = [a + k * front for k in range(count)]
        if rest >= LEAST * front:
            cuts.append(a + count * front)
        cuts.append(c)
        made = []
        for left, right in zip(cuts, cuts[1:]):
            lot = shapely.intersection(band, shapely.box(
                left, y0 - 1, right, y1 + 1))
            parts = [p for p in shapely.get_parts(lot)
                     if p.geom_type == "Polygon" and p.area > 0.5]
            if parts:
                made.append(max(parts, key=lambda p: p.area))
        out += made if not r else made[::-1]
    back = [shapely.affinity.rotate(lot, way, origin=middle,
                                    use_radians=True) for lot in out]
    return [[[round(x, 4), round(y, 4)] for x, y in
             shapely.simplify(lot, 0.01).exterior.coords[:-1]]
            for lot in back]


def numbered(d: dict) -> dict:
    """``d`` with its lots made from its outline."""
    made = divided(d["outline"], d["front"], d["deep"])
    return {**d, "lots": [{"name": f"{d['prefix']}{d['first'] + k}",
                           "pts": pts} for k, pts in enumerate(made)]}


def enclosed(terrain, at) -> list | None:
    """What the roads leave round the place ``at``: the outline of the block
    it is in, None where nothing closes it."""
    from core import roads
    from core.site_lay import triangles_of
    parts = []
    for road in roads.roads_of(terrain):
        tris, _f = triangles_of(road.mesh)
        parts += list(shapely.polygons(
            roads.placed(road, tris)[:, :, :2]))
    if not parts:
        return None
    whole = shapely.union_all(parts, grid_size=1e-3).buffer(0.02).buffer(
        -0.02)
    for part in shapely.get_parts(whole):
        for hole in part.interiors:
            block = shapely.Polygon(hole)
            if block.area > 20 and block.contains(shapely.Point(at)):
                return [list(p) for p in shapely.simplify(
                    block, 0.02).exterior.coords[:-1]]
    return None


# ---- Measures ------------------------------------------------------------------

def measures(lot) -> dict:
    """``{area, perimeter, sides, middle}`` of a lot; the sides that only
    round a corner are told as one."""
    got = civil.call("parcel", pts=lot["pts"])
    shape = shapely.Polygon(lot["pts"])
    corners = shapely.get_coordinates(shapely.simplify(
        shape, 0.3).exterior)
    sides = np.hypot(*np.diff(corners, axis=0).T).tolist()
    spot = shape.representative_point() if not shape.contains(
        shape.centroid) else shape.centroid
    return {"area": got["area"], "perimeter": got["perimeter"],
            "sides": sides, "middle": (spot.x, spot.y)}


# ---- On the ground --------------------------------------------------------------

def lines_mesh(terrain, d: dict):
    """The outlines of the lots on the ground of the ``terrain`` as it is."""
    from PySide6.QtGui import QVector3D

    from core import roads
    from core.mesh import Mesh
    mesh = Mesh()
    seen, runs = set(), []
    for lot in d["lots"]:
        ring = [*lot["pts"], lot["pts"][0]]
        for a, b in zip(ring, ring[1:]):
            pair = frozenset(((round(a[0], 2), round(a[1], 2)),
                              (round(b[0], 2), round(b[1], 2))))
            if pair in seen or len(pair) < 2:
                continue
            seen.add(pair)
            n = max(1, math.ceil(math.dist(a, b) / 1.5))
            runs.append([(a[0] + (b[0] - a[0]) * k / n,
                          a[1] + (b[1] - a[1]) * k / n)
                         for k in range(n + 1)])
    if not runs:
        return mesh
    spots = [p for run in runs for p in run]
    high = civil.call("heights", key=roads.ground_key(terrain, works=True),
                      at=spots)
    known = [z for z in high if z is not None]
    at = iter(QVector3D(x, y, (z if z is not None else min(known, default=0))
                        + ABOVE) for (x, y), z in zip(spots, high))
    for run in runs:
        points = [next(at) for _p in run]
        for a, b in zip(points, points[1:]):
            mesh.add_edge(a, b)
    return mesh


def redraw(terrain) -> None:
    """The lines of every block on the ground as it is now."""
    for block in blocks_of(terrain):
        block.mesh.restore_state(lines_mesh(
            terrain, data(block)).capture_state())


# ---- Commands --------------------------------------------------------------------

class AddBlockCommand(Command):
    """A block with that ``outline`` divided into lots, in the terrain."""

    keeps_paint = True

    def __init__(self, terrain, outline, **values) -> None:
        self.terrain, self.group = terrain, None
        self.data = {**NEW, **values, "outline": [
            [float(x), float(y)] for x, y in outline]}
        self._before = None

    def do(self, scene) -> None:
        from PySide6.QtGui import QMatrix4x4

        from core import terrain_platform as tp
        from core.group import Group
        t = self.terrain
        if self.group is None:
            d = numbered(self.data)
            if not d["lots"]:
                raise CommandRejected(tr("There is no room for a lot there"))
        self._before = (tp._ext_state(t), t.xform, t.component)
        if not tp.has_base(t):
            tp._set_entry(t, base=tp._pack(t.mesh), sig=[],
                          fp=tp.mesh_print(t.mesh))
        if self.group is None:
            names = {c.name for c in t.children or ()}
            g = Group(name=next(n for n in (
                tr("Block {n}", n=k) for k in range(1, 9999))
                if n not in names))
            g.ext = {KEY: d}
            g.xform = QMatrix4x4()
            g.component = False
            g.mesh.restore_state(lines_mesh(t, d).capture_state())
            self.group = g
        if t.xform is None:
            t.xform = QMatrix4x4()
            t.component = False
        t.children.append(self.group)
        tp._dirty(scene)

    def undo(self, scene) -> None:
        from core import terrain_platform as tp
        t = self.terrain
        if self.group in t.children:
            t.children.remove(self.group)
        ext, t.xform, t.component = self._before
        t.ext = tp._ext_state_copy(ext)
        tp._dirty(scene)


class EditBlockCommand(Command):
    """Other values for a block; those it is divided by divide it again,
    ``lots`` are taken as given."""

    keeps_paint = True

    def __init__(self, terrain, block, **values) -> None:
        self.terrain, self.block, self.values = terrain, block, values
        self._before = self._after = None

    def do(self, scene) -> None:
        from core import terrain_platform as tp
        block = self.block
        if self._after is None:
            d = {**data(block), **copy.deepcopy(self.values)}
            if "lots" not in self.values:
                d = numbered(d)
            if not d["lots"]:
                raise CommandRejected(tr("There is no room for a lot there"))
            self._before = block.ext, block.mesh.capture_state()
            self._after = ({**block.ext, KEY: d}, lines_mesh(
                self.terrain, d).capture_state())
        block.ext = self._after[0]
        block.mesh.restore_state(self._after[1])
        tp._dirty(scene)

    def undo(self, scene) -> None:
        from core import terrain_platform as tp
        self.block.ext = self._before[0]
        self.block.mesh.restore_state(self._before[1])
        tp._dirty(scene)


def joined(d: dict, names) -> list | None:
    """The lots of ``d`` with those of ``names`` as one, under the first of
    them; None when they do not touch."""
    chosen = [lot for lot in d["lots"] if lot["name"] in names]
    if len(chosen) < 2:
        return None
    whole = shapely.union_all([shapely.Polygon(lot["pts"]).buffer(0.005)
                               for lot in chosen]).buffer(-0.005)
    if whole.geom_type != "Polygon" or whole.interiors:
        return None
    one = {**chosen[0], "pts": [
        [round(x, 4), round(y, 4)] for x, y in
        shapely.simplify(whole, 0.01).exterior.coords[:-1]]}
    return [one if lot is chosen[0] else lot for lot in d["lots"]
            if lot is chosen[0] or lot not in chosen]


def split(d: dict, name: str, parts: int = 2) -> list:
    """The lots of ``d`` with one of them divided in equal parts of its
    front: each goes on reaching the street."""
    way = _longest(shapely.Polygon(d["outline"]))
    out = []
    for lot in d["lots"]:
        if lot["name"] != name:
            out.append(lot)
            continue
        shape = shapely.Polygon(lot["pts"])
        flat = shapely.affinity.rotate(shape, -way, origin=shape.centroid,
                                       use_radians=True)
        x0, y0, x1, y1 = flat.bounds
        for k in range(parts):
            piece = shapely.intersection(flat, shapely.box(
                x0 + (x1 - x0) * k / parts, y0 - 1,
                x0 + (x1 - x0) * (k + 1) / parts, y1 + 1))
            piece = shapely.affinity.rotate(
                piece, way, origin=shape.centroid, use_radians=True)
            out.append({"name": name if not k else f"{name}{chr(64 + k)}",
                        "pts": [[round(x, 4), round(y, 4)] for x, y in
                                piece.exterior.coords[:-1]]})
    return out
