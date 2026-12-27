# SPDX-License-Identifier: GPL-3.0-or-later
"""Walls of the BIM engine: their types in layers, drawn or made out of
modelled blocks, split, measured, and let go back into plain groups. Each
function that changes the model returns the command to execute."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PySide6.QtGui import QMatrix4x4, QQuaternion, QVector3D

from core import bim_types
from core.bim_engine import EngineRefused
from core.bim_link import (BimCommand, BimLink, _Found, carry_paint,
                           element_id, matrix_of, number, why)
from core.bim_types import centimetres, thickness_of
from core.history import (AssignLayerCommand, Command, CompoundCommand,
                          InsertGroupCommand, SetLayersVisibleCommand)
from core.i18n import tr

#: A wall on the last level is this tall (metres).
TALL = 3.0


def current_thickness(scene) -> float:
    """How thick a wall drawn now will be."""
    link = scene.bim
    kind = bim_types.next_type(link, "wall") if link is not None else None
    return (thickness_of(bim_types.read(link, kind)) if kind else 0) or 0.15


# ---- Walls -------------------------------------------------------------------

def add_wall(a, b, z: float, top: int | None = None,
             height: float | None = None) -> BimCommand:
    """A wall from ``a`` to ``b`` (x, y) on the level at ``z``, up to the
    level ``top`` — the next one unless said — or ``height`` tall."""
    def work(link, scene):
        level = link.level_at(scene, z)
        if height:
            return _add(link, a, b, level, bim_types.next_type(link, "wall"),
                        height=height)
        there = {lv["id"] for lv in link.levels() if lv["z"] > level["z"]}
        end = top if top in there else link.top_of(level)
        return _add(link, a, b, level, bim_types.next_type(link, "wall"),
                    top_level=end, height=None if end else TALL)
    return BimCommand(work)


def _add(link, a, b, level, kind: int, **args) -> str:
    return link.id_of(link.run(
        "wall_create", level=level["id"], type=kind,
        start=[float(a[0]), float(a[1])], end=[float(b[0]), float(b[1])],
        **args)["id"])


def axis_of(link: BimLink, wall: str):
    """The ends ``(a, b)`` of the wall's line in plan."""
    params = link.params(wall)["params"]
    return np.array(params["start"]), np.array(params["end"])


def split(link: BimLink, wall, point) -> BimCommand:
    """The ``wall`` (its group) in two at the point of its line nearest
    ``point`` (x, y); its paint, layer and holder are those of both."""
    a, b = axis_of(link, element_id(wall))
    way = b - a
    t = float(np.clip((np.array(point) - a) @ way / (way @ way), 0.0, 1.0))
    at = (a + way * t).round(5).tolist()
    mesh, given = wall.mesh, link.shown[element_id(wall)].given
    matrix = matrix_of(link.home(), wall)

    def work(link, _scene):
        made = link.run("element_split", id=number(element_id(wall)),
                        point=at)
        return [link.id_of(made[k]) for k in ("original", "created")]

    def then(link, scene, step):
        for i in step.result:
            part = link.shown[i].group
            carry_paint(mesh, part.mesh, matrix, given,
                        at=matrix_of(scene, part))
    return BimCommand(work, then, beside=wall)


def square_off(link: BimLink, n: int) -> None:
    """The wall ``n`` (the engine's number) without the outline of its own it
    took from a sloped face or a gable, inside a command: with one, it does
    not hear of the level it goes up to nor of its height."""
    if link.params(link.id_of(n))["params"].get("profile"):
        link.run("wall_profile_remove", wall=n)


def let_go(groups) -> BimCommand:
    """These elements as plain groups: out of the engine and its tables."""
    found = _Found()
    found.loose = [(g, element_id(g)) for g in groups]
    return BimCommand(lambda link, scene: link.catch_up(found, ()))


# ---- Out of modelled blocks --------------------------------------------------

@dataclass
class Block:
    """A modelled piece to turn into walls, as it is in the model: under
    its holders' matrix, layer and paint."""

    group: object
    matrix: object
    layer: str | None
    paint: dict | None


#: A mass leaning no more than this (the sine) was pushed up from sloped
#: ground: past it, it was modelled leaning.
LEAN = 0.18


def plumb(faces, matrix):
    """The matrix that stands upright the modelled ``faces`` (under
    ``matrix``, or None) when the whole of them lean, as those pushed up from
    a rectangle drawn on sloped ground do: turned about their lowest corner,
    each keeps its size. ``matrix`` itself when they do not."""
    sides, flats = [], []
    for outer, _holes in _rings(faces, matrix):
        edges = np.roll(outer, -1, 0) - outer
        size = np.linalg.norm(edges, axis=1)
        up = size > 1e-6
        ways = edges[up] / size[up, None]
        ways = ways[np.abs(ways[:, 2]) > (1 - LEAN ** 2) ** 0.5]
        sides.append(ways * np.sign(ways[:, 2:]))
        n = np.cross(outer - outer[0], np.roll(outer, -1, 0) - outer[0]).sum(0)
        n /= np.linalg.norm(n) or 1.0
        if abs(n[2]) > (1 - LEAN ** 2) ** 0.5:
            flats.append((n * np.sign(n[2]), outer))
    sides = np.concatenate(sides) if sides else np.empty((0, 3))
    if not len(sides):
        return matrix
    way = sides.mean(0)
    way /= np.linalg.norm(way)
    if (np.hypot(way[0], way[1]) < 1e-5
            or np.abs(sides - way).max() > 2e-3
            or not any(n @ way > 1 - 1e-6 for n, _o in flats)):
        return matrix
    corners = np.concatenate([outer for _n, outer in flats])
    foot = QVector3D(*corners[corners[:, 2].argmin()].tolist())
    turn = QMatrix4x4()
    turn.translate(foot)
    turn.rotate(QQuaternion.rotationTo(QVector3D(*way.tolist()),
                                       QVector3D(0, 0, 1)))
    turn.translate(-foot)
    return turn if matrix is None else turn * matrix


def blocks_in(groups) -> list:
    """The :class:`Block` of ``groups``: a container with nothing of its own
    stands for what it holds."""
    out = []

    def walk(group, base, layer, paint):
        m = group.xform if base is None else (
            base if group.xform is None else base * group.xform)
        layer, paint = group.layer or layer, group.material or paint
        if group.mesh.faces:
            if element_id(group) is None:
                out.append(Block(group, plumb(group.mesh.faces, m),
                                 layer, paint))
        else:
            for child in group.children or ():
                walk(child, m, layer, paint)
    for group in groups:
        walk(group, None, None, None)
    return out


def read(block: Block):
    """The :class:`core.wall_trace.Trace` of ``block``; ``NotAWall`` with
    the reason when it cannot be taken apart."""
    from core.group import iter_placements
    from core.solids import is_solid
    from core.terrain_mesh import is_terrain
    from core.wall_trace import NotAWall, trace
    if is_terrain(block.group):
        raise NotAWall("complex")
    if any(element_id(g) for g, _m in iter_placements(block.group)):
        raise NotAWall("holds")
    out = trace(faces_of(block.group.mesh, block.matrix))
    if out.sloped and not is_solid(block.group):
        raise NotAWall("open")           # nothing to cut the slope out of
    return out


def faces_of(mesh, matrix) -> list:
    """The faces in the world, as :func:`core.wall_trace.trace` reads
    them."""
    return _rings(mesh.faces, matrix)


def _rings(faces, matrix) -> list:
    def ring(points):
        return np.array([(p if matrix is None else matrix.map(p)).toTuple()
                         for p in points], dtype=float)
    return [(ring(f.vertices), [ring(h) for h in f.holes or ()])
            for f in faces]


class _RetireCommand(Command):
    """The IFC tags of the blocks put away: the walls are the objects now,
    and the tables would count both."""

    def __init__(self, groups) -> None:
        self._groups = groups
        self._tags: list = []

    def do(self, scene) -> None:
        self._tags = [(g, g.ifc, [(f, f.attrs.pop("ifc")) for f in
                                  g.mesh.faces if "ifc" in f.attrs])
                      for g in self._groups]
        for g in self._groups:
            g.ifc = None
        scene.version += 1

    def undo(self, scene) -> None:
        for g, tag, faces in self._tags:
            g.ifc = tag
            for f, mine in faces:
                f.attrs["ifc"] = mine
        scene.version += 1


def convert(blocks, instead=None) -> CompoundCommand:
    """Walls in the place of modelled blocks. ``blocks``: ``[(block, [(wall,
    type or None)], left)]`` — the :class:`core.wall_trace.Wall` taken
    from each :class:`Block`, their types (None: a masonry type of that
    thickness), and the group of what stays modelled, or None. The blocks
    themselves go to a hidden layer, so nothing that was modelled is lost, unless
    ``instead``, a list of commands, does something else with them."""
    made: list = []
    taken = {id(wall) for _b, walls, _l in blocks for wall, _k in walls}

    def work(link, scene):
        kinds: dict = {}
        n = 0
        for block, walls, _left in blocks:
            for wall, kind in walls:
                n += 1
                thick = nominal(wall.thickness)
                kind = kind or kinds.get(thick)
                if kind is None:
                    kind = kinds[thick] = type_for(link, scene, thick)
                try:
                    i = _place(link, scene, wall, kind, taken)
                except EngineRefused as exc:
                    raise EngineRefused(tr(
                        "Wall {n}: {reason}", n=n,
                        reason=why(str(exc)))) from exc
                made.append((block, wall, i))
        for k, (_b, wall, i) in enumerate(made):
            for _b2, other, j in made[k + 1:]:
                if _cross(wall, other):
                    link.run("geometry_join", first=number(i),
                             second=number(j))
        return [i for _b, _w, i in made]

    def then(link, _scene, _step):
        for block, wall, i in made:
            mine = link.shown[i].group
            mine.layer = block.layer
            thick = thickness_of(bim_types.of(link, i))
            carry_paint(block.group.mesh, mine.mesh, block.matrix, (),
                        block.paint,
                        reach=abs(thick - wall.thickness) / 2 + 1e-3)
    hidden = tr("Original model")
    groups = [b.group for b, _w, _l in blocks]
    first = [BimCommand(work, then),
             *(InsertGroupCommand(left) for _b, _w, left in blocks if left)]
    if instead is not None:
        return CompoundCommand([*first, *instead])
    return CompoundCommand([
        *first,
        _RetireCommand(groups),
        AssignLayerCommand(groups, hidden),
        SetLayersVisibleCommand([hidden], False)])


def _cross(one, other) -> bool:
    """Whether two traced walls go through each other: what they share is
    one's alone."""
    if min(one.top, other.top) <= max(one.base, other.base):
        return False
    def sides(wall, by):
        n = np.array((-wall.along[1], wall.along[0]))
        return ((by.a - wall.a) @ n) * ((by.b - wall.a) @ n) < -1e-6
    return sides(one, other) and sides(other, one)


def nominal(thickness: float) -> float:
    """A modelled thickness as walls are named, to the millimetre."""
    return round(thickness, 3)


def _core(kind: dict) -> dict:
    return max(kind["layers"], key=lambda lay: lay["thickness"])


def _model_type(link, category: str) -> tuple:
    """``(the next one's type, all of them)``, of those made of layers."""
    first = bim_types.next_type(link, category)
    kinds = [k for k in (bim_types.read(link, t["id"])
                         for t in link.types(category)) if k["layers"]]
    return next((k for k in kinds if k["id"] == first), None) or min(
        kinds, key=lambda k: k["id"]), kinds


def fitting_type(link, thickness: float,
                 category: str = "wall") -> int | None:
    """The project's type of that thickness with the core of the next
    one's."""
    like, kinds = _model_type(link, category)
    same = [k["id"] for k in kinds
            if _core(k)["material"] == _core(like)["material"]
            and abs(thickness_of(k) - thickness) < 5e-4]
    return like["id"] if like["id"] in same else min(same, default=None)


def type_for(link, scene, thickness: float, category: str = "wall") -> int:
    """:func:`fitting_type`, else a copy of the next one's type with its
    finishes and another core."""
    found = fitting_type(link, thickness, category)
    if found is not None:
        return found
    like, _kinds = _model_type(link, category)
    layers = [dict(lay) for lay in like["layers"]]
    core = _core({"layers": layers})
    rest = thickness_of(like) - core["thickness"]
    if thickness - rest < 0.04:           # bare: no room for the finishes
        layers = [{**core, "thickness": thickness}]
    else:
        core["thickness"] = round(thickness - rest, 4)
    return bim_types.make(link, scene, like["id"], tr(
        "{material} {n} cm", material=core["material"],
        n=centimetres(thickness)), layers)


def _place(link, scene, wall, kind: int, taken) -> str:
    # The corner with a wall that stays modelled is all this one's.
    start, end = (0.0 if met is None or id(met) in taken else reach
                  for met, reach in zip(wall.meets, wall.reach))
    level = link.level_at(scene, wall.base)
    top = next((lv["id"] for lv in link.levels()
                if lv["id"] in link.level_ids.values()
                and abs(lv["z"] - wall.top) < 1e-3), None)
    i = _add(link, (wall.a - wall.along * start).round(4),
             (wall.b + wall.along * end).round(4), level, kind,
             base_offset=round(wall.base - level["z"], 4), top_level=top,
             height=None if top else round(wall.top - wall.base, 4))
    for along, sill, width, height in wall.openings:
        link.run("wall_opening_create", wall=number(i),
                 offset=round(along + start, 4), sill=round(sill, 4),
                 width=round(width, 4), height=round(height, 4))
    return i


def sheets_of(faces, mesh) -> list:
    """The faces that close no solid: every one of their edges has others
    enough without them, or none."""
    return [f for f in faces if all(
        (e := mesh.find_edge(a, b)) is None or len(e.faces) % 2
        for loop in (f.loop, *f.hole_loops)
        for a, b in zip(loop, loop[1:] + loop[:1]))]


def pieces_in(groups) -> list:
    """A :class:`Block` for every group with faces of its own, at any depth;
    the elements are none."""
    out = []

    def walk(group, base, layer, paint):
        m = group.xform if base is None else (
            base if group.xform is None else base * group.xform)
        layer, paint = group.layer or layer, group.material or paint
        if group.mesh.faces and element_id(group) is None:
            out.append(Block(group, m, layer, paint))
        for child in group.children or ():
            walk(child, m, layer, paint)
    for group in groups:
        walk(group, None, None, None)
    return out


def remains(block: Block, trace, walls):
    """What the ``walls`` taken from a block do not cover of its own faces, in
    the world, as a group; None when that is nothing."""
    from core.group import Group
    left = _uncovered(block, trace, walls)
    for f in sheets_of(block.group.mesh.faces, block.group.mesh):
        # A floor drawn between the walls bounds no solid: it stays.
        left = left or Group()
        kept = left.mesh.add_face(
            [p if block.matrix is None else block.matrix.map(p)
             for p in f.vertices],
            [[p if block.matrix is None else block.matrix.map(p) for p in h]
             for h in f.holes])
        kept.attrs = {**(block.paint or {}), **f.attrs}
    return left


def leftover(block: Block, trace, walls):
    """:func:`remains` with the groups the block holds, as a group."""
    from core.group import Group, copy_group
    left = remains(block, trace, walls)
    kids = [copy_group(c) for c in block.group.children or ()]
    if left is None and not kids:
        return None
    left = left or Group()
    left.name, left.layer = block.group.name, block.layer
    if kids:
        for kid in kids:
            kid.xform = ((block.matrix or QMatrix4x4())
                         * (kid.xform or QMatrix4x4()))
        left.adopt(kids)
        left.component = False
    return left


def _uncovered(block: Block, trace, walls):
    import shapely
    from shapely.ops import unary_union

    from core.group import Group
    from core.mesh import Mesh
    from core.solids import SUBTRACT, SolidError, run
    group = block.group
    if trace.sloped and walls:
        # Slopes stay as they were modelled: the walls taken out of it.
        rest = Group(group.mesh)
        rest.xform, rest.material = block.matrix, block.paint
        for wall in walls:
            for z0, z1, shape in wall.parts():
                box = Group(Mesh())
                for poly in getattr(shape, "geoms", (shape,)):
                    _prism(box.mesh, poly, z0, z1)
                try:
                    rest = run(SUBTRACT, [box, rest])[1][0]
                except SolidError as exc:
                    if str(exc) == "empty":
                        return None
                    if str(exc) != "no overlap":
                        raise
        return rest
    skipped = [w for w in trace.walls if w not in walls]
    layers = []
    for z0, z1, shape in trace.cuts:
        z = (z0 + z1) / 2
        rest = [p for a, b, p in trace.pieces if (a, b) == (z0, z1)]
        taken = unary_union([w.at(z) for w in walls])
        rest += [shape.intersection(w.at(z)).difference(taken)
                 for w in skipped]
        rest = unary_union(rest)
        if not rest.is_empty:
            if layers and layers[-1][1] == z0 and shapely.equals_exact(
                    layers[-1][2].normalize(), rest.normalize(), 1e-3):
                layers[-1][1] = z1
            else:
                layers.append([z0, z1, rest])
    if not layers:
        return None
    mesh = Mesh()
    for z0, z1, shape in layers:
        for poly in getattr(shape, "geoms", (shape,)):
            if poly.geom_type == "Polygon":
                _prism(mesh, poly.simplify(1e-4), z0, z1)
    carry_paint(group.mesh, mesh, block.matrix, (), block.paint)
    return Group(mesh)


def _prism(mesh, poly, z0: float, z1: float) -> None:
    from shapely.geometry.polygon import orient
    poly = orient(poly)
    rings = [list(r.coords)[:-1] for r in (poly.exterior, *poly.interiors)]

    def at(ring, z):
        return [QVector3D(x, y, z) for x, y in ring]
    mesh.add_face(at(rings[0], z1), [at(r, z1) for r in rings[1:]] or None)
    mesh.add_face(at(rings[0], z0)[::-1],
                  [at(r, z0)[::-1] for r in rings[1:]] or None)
    for ring in rings:
        low, high = at(ring, z0), at(ring, z1)
        for k in range(len(ring)):
            n = (k + 1) % len(ring)
            mesh.add_face([low[k], low[n], high[n], high[k]])


# ---- Measures ----------------------------------------------------------------

def _open_area(link: BimLink, n: int, wall: int) -> float:
    """The hole the opening ``n`` makes in its wall (m²)."""
    known = link.query("element_get", id=n)["derived"]
    if "area" in known:
        return known["area"]
    a, b = axis_of(link, link.id_of(wall))
    points = link.shown[link.id_of(n)].points
    along = points[:, :2] @ ((b - a) / np.linalg.norm(b - a))
    return float(np.ptp(along) * np.ptp(points[:, 2]))


def measure(link: BimLink, walls) -> dict:
    """The engine's quantities of the walls together: ``length``, ``area``
    of one side (m²), ``volume``, how many ``openings`` and their area
    (``open``), and ``materials`` — ``[name, m², m³]`` of each, from the
    most volume down. ``painted``: ``[name, m²]`` of what was painted by
    hand on their sides."""
    from core.bim import face_net_area
    out = {"length": 0.0, "area": 0.0, "volume": 0.0, "openings": 0,
           "open": 0.0}
    materials: dict = {}
    for wall in walls:
        derived = link.params(wall)["derived"]
        out["length"] += derived["length"]
        out["volume"] += derived["volume"]
        out["area"] += derived["volume"] / derived["thickness"]
        for lay in derived.get("layers") or ():
            row = materials.setdefault(lay["material"], [0.0, 0.0])
            row[0] += lay["volume"] / lay["thickness"]
            row[1] += lay["volume"]
    hosts = {number(w) for w in walls}
    for n, row in link.project["elements"].items():
        if row["host"] in hosts:
            out["openings"] += 1
            out["open"] += _open_area(link, int(n), row["host"])
    painted: dict = {}
    for wall in walls:
        shown = link.shown.get(wall)
        a, b = axis_of(link, wall)
        way = QVector3D(*((b - a) / np.linalg.norm(b - a)), 0.0)
        for f in shown.group.mesh.faces if shown else ():
            normal = f.normal()
            if abs(normal.z()) > 0.01 or abs(
                    QVector3D.dotProduct(normal, way)) > 0.01:
                continue                  # its top, or one of its ends
            name = f.attrs.get("mat")
            if name not in shown.given and (name or "color" in f.attrs):
                name = name or tr("Colour without a name")
                painted[name] = painted.get(name, 0.0) + face_net_area(f)
    out["materials"] = sorted(([n, *v] for n, v in materials.items()),
                              key=lambda r: -r[2])
    out["painted"] = sorted(([n, v] for n, v in painted.items()),
                            key=lambda r: -r[1])
    return out
