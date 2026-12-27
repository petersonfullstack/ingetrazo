# SPDX-License-Identifier: GPL-3.0-or-later
"""Platforms that are more than level ground with slopes: tilted — a yard
that drains, a ramp — or held by retaining walls on some of their sides. They
are laid in the terrain with CivilCraft's calculations (:mod:`core.civil`), as
the roads are; the others go on as :mod:`core.terrain_platform` stamps them."""
from __future__ import annotations

import math

import numpy as np
import shapely

from core import civil
from core.i18n import tr

KEY = "platform"
WALLS = "pad_walls"
#: How thick a retaining wall is and how far it goes under the lower side.
THICK, DEEP = 0.20, 0.30


def _entry(pad) -> dict:
    return pad.ext.get(KEY) or {}


def walls_of(pad, count: int) -> list:
    """Which of the ``count`` sides of the outline are held by a wall."""
    walls = [bool(w) for w in _entry(pad).get("walls") or ()]
    return walls if len(walls) == count else [False] * count


def tilt_of(pad) -> tuple:
    """``(rise over run, the way it rises in degrees)``."""
    grade, way = _entry(pad).get("tilt") or (0.0, 0.0)
    return float(grade), float(way)


def special(pad) -> bool:
    return bool(any(_entry(pad).get("walls") or ()) or tilt_of(pad)[0])


def heights(poly, level: float, tilt) -> list:
    """The height of each corner: ``level`` in the middle of them."""
    grade, way = tilt
    if not grade:
        return [level] * len(poly)
    cx = sum(p[0] for p in poly) / len(poly)
    cy = sum(p[1] for p in poly) / len(poly)
    gx, gy = (grade * f(math.radians(way)) for f in (math.cos, math.sin))
    return [level + gx * (x - cx) + gy * (y - cy) for x, y in poly]


def kept_walls(poly, old_poly, walls) -> list:
    """The walls of an outline that changed: each side has what the side it
    comes from had."""
    if not any(walls) or not old_poly:
        return [False] * len(poly)
    sides = [shapely.LineString([a, b])
             for a, b in zip(old_poly, old_poly[1:] + old_poly[:1])]
    if len(poly) == len(old_poly):
        return list(walls)
    return [walls[int(np.argmin([side.distance(shapely.Point(
        (a[0] + b[0]) / 2, (a[1] + b[1]) / 2)) for side in sides]))]
        for a, b in zip(poly, poly[1:] + poly[:1])]


def asked(pad, described) -> dict:
    """The platform as :mod:`core.civil` takes it."""
    poly, level, slopes = described
    walls = walls_of(pad, len(poly))
    high = heights(poly, level, tilt_of(pad))
    return {
        "id": pad.uid, "name": "", "z": level, "cut": 100 / slopes[0],
        "fill": 100 / slopes[0],
        "pts": [{"x": x, "y": y, "z": z} for (x, y), z in zip(poly, high)],
        "sides": {"wallT": THICK, "wallLimit": 1e6, "maxSlope": None, "u": "m",
                  "edges": [
            {"wall": True} if wall else {"cut": 100 / s, "fill": 100 / s}
            for wall, s in zip(walls, slopes)]}}


def wall_mesh(runs):
    """The retaining walls as solids: their top at the higher side."""
    from PySide6.QtGui import QVector3D

    from core.mesh import Mesh
    from core.roads import paint_of
    mesh = Mesh()
    for run in runs:
        rows = [(np.array(p[:2]), np.array(p[2:4]), max(p[4], p[5]),
                 min(p[4], p[5]) - DEEP) for p in run["pts"]]
        if run["closed"]:
            rows.append(rows[0])
        if len(rows) < 2 or max(r[2] - r[3] for r in rows) < DEEP + 0.03:
            continue

        def put(*corners) -> None:
            face = mesh.add_face([QVector3D(*map(float, c))
                                  for c in corners])
            if face is not None:
                face.attrs.update(paint_of("curb"))
        for (a, b, top, low), (c, d, top2, low2) in zip(rows, rows[1:]):
            put((*a, low), (*a, top), (*c, top2), (*c, low2))
            put((*b, low), (*d, low2), (*d, top2), (*b, top))
            put((*a, top), (*b, top), (*d, top2), (*c, top2))
        if not run["closed"]:
            for (a, b, top, low), flip in ((rows[0], False),
                                           (rows[-1], True)):
                ring = [(*a, low), (*b, low), (*b, top), (*a, top)]
                put(*(ring[::-1] if flip else ring))
    for e in mesh.edges:
        if len(e.faces) == 2:
            one, two = (f.normal().toTuple() for f in e.faces)
            e.soft = float(np.dot(one, two)) > 0.98
    return mesh


def strips(runs) -> shapely.Geometry:
    """Where the walls stand, in plan."""
    out = []
    for run in runs:
        rows = run["pts"] + run["pts"][:1] * run["closed"]
        out += [shapely.Polygon([a[:2], b[:2], b[2:4], a[2:4]])
                for a, b in zip(rows, rows[1:])]
    return shapely.union_all(shapely.make_valid(out)) if out \
        else shapely.Polygon()


def group_in(pad, made=True):
    """The group of a platform's walls, inside it."""
    from PySide6.QtGui import QMatrix4x4

    from core.group import Group
    found = next((c for c in pad.children or ()
                  if isinstance(c.ext, dict) and c.ext.get(WALLS)), None)
    if found is None and made:
        found = Group(name=tr("Retaining walls"))
        found.ext = {WALLS: True}
        found.xform = QMatrix4x4()
        found.component = False
        pad.children.append(found)
    return found


def quantities(pad) -> dict | None:
    """What its walls measure, as they stand: length, face and height."""
    group = group_in(pad, made=False)
    return (_entry(pad).get("measured") if group is not None
            and group.mesh.faces else None)


def balanced_level(terrain, pad, loss: float = 0.0) -> float | None:
    """The level at which the earth cut, less what is lost when it is
    packed, makes the fill of the platform and its slopes."""
    from core import roads
    from core.site_lay import Soup
    from core.terrain_platform import describe
    poly, level, slopes = describe(pad)
    tris = roads.bare(terrain)
    room = 40.0
    low = np.min(poly, axis=0) - room
    high = np.max(poly, axis=0) + room
    near = ((tris[:, :, :2].max(1) >= low)
            & (tris[:, :, :2].min(1) <= high)).all(1)
    if not near.any():
        return None
    points, index = Soup(tris[near], np.zeros(near.sum())).indexed()
    key = civil.ground(points, index, f"{terrain.uid}:near")
    grade, way = tilt_of(pad)
    got = civil.call(
        "balance", key=key, pad=asked(pad, (poly, level, slopes)),
        gx=grade * math.cos(math.radians(way)),
        gy=grade * math.sin(math.radians(way)),
        cx=sum(p[0] for p in poly) / len(poly),
        cy=sum(p[1] for p in poly) / len(poly), factor=1 - loss)
    return got["z"] if got["ok"] else None
