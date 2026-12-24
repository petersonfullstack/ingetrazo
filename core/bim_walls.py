# SPDX-License-Identifier: GPL-3.0-or-later
"""Walls of the BIM engine: their types in layers, drawn or made out of
modelled blocks, split, measured, and let go back into plain groups. Each
function that changes the model returns the command to execute."""
from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
from PySide6.QtGui import QMatrix4x4, QVector3D

from core.bim_engine import EngineRefused
from core.bim_link import (BimCommand, BimLink, _Found, carry_paint,
                           element_id, matrix_of, why)
from core.history import (AssignLayerCommand, Command, CompoundCommand,
                          InsertGroupCommand, RestampMaterialCommand,
                          SetLayersVisibleCommand)
from core.i18n import tr
from core.units import localized

#: A wall on the last level is this tall (metres).
TALL = 3.0

PAINT = ("Paint coat", (0.96, 0.95, 0.93))
PLASTER = ("Cement plaster", (0.82, 0.80, 0.76))
ROUGHCAST = ("Cement roughcast", (0.62, 0.61, 0.59))
BRICK = ("Ceramic brick", (0.72, 0.42, 0.29))
#: What the layers window offers beside the document's own materials.
MATERIALS = (PAINT, PLASTER, ROUGHCAST, BRICK,
             ("Concrete block", (0.66, 0.67, 0.67)),
             ("Reinforced concrete", (0.57, 0.58, 0.58)),
             ("Gypsum plaster", (0.93, 0.93, 0.91)),
             ("Drywall board", (0.88, 0.88, 0.85)),
             ("Laying mortar", (0.70, 0.69, 0.65)),
             ("Ceramic tile", (0.90, 0.89, 0.86)),
             ("Stone cladding", (0.55, 0.53, 0.50)),
             ("Insulation", (0.93, 0.83, 0.55)),
             ("Waterproofing", (0.20, 0.21, 0.23)))
#: The finish of a masonry wall's side, from the outside in (metres).
FINISH = ((PAINT, 0.001), (PLASTER, 0.019), (ROUGHCAST, 0.005))


def default_layers(thickness: float) -> list[dict]:
    """A masonry wall of ``thickness`` metres: brick between two finishes,
    or bare where they would leave it no core."""
    finish = sum(t for _m, t in FINISH)
    bare = thickness < 2 * finish + 0.04
    side = [] if bare else [_layer(m, t) for m, t in FINISH]
    core = _layer(BRICK, thickness if bare else
                  round(thickness - 2 * finish, 4), True)
    return [*side, core, *side[::-1]]


def _layer(material, thickness: float, core: bool = False) -> dict:
    return {"material": tr(material[0]), "color": material[1],
            "thickness": thickness, "core": core}


def type_name(thickness: float) -> str:
    return tr("Wall {n} cm", n=localized(f"{thickness * 100:.2f}".rstrip(
        "0").rstrip(".")))


# ---- Types -------------------------------------------------------------------

def types(link: BimLink) -> list[dict]:
    """The project's wall types by name: ``id``, ``name``, ``layers``."""
    return sorted((_type(link, i) for i, n in link.nodes.items()
                   if n["type"] == "IfcWallType"), key=lambda t: t["name"])


def _type(link: BimLink, i: str) -> dict:
    layers = next((link.nodes[r["relating"]]["props"]["layers"]
                   for r in link.nodes.values()
                   if r["type"] == "IfcRelAssociatesMaterial"
                   and i in r["related"]), [])
    out = []
    for lay in layers:
        material = link.nodes[lay["material"]]
        out.append({"material": material["name"],
                    "color": _rgb(material["props"]["color"]),
                    "thickness": lay["thickness"],
                    "core": bool(lay.get("core"))})
    return {"id": i, "name": link.nodes[i]["name"], "layers": out}


def _rgb(color: str) -> tuple:
    return tuple(int(color[k:k + 2], 16) / 255 for k in (1, 3, 5))


def type_of(link: BimLink, wall: str) -> dict | None:
    """The type of the wall ``wall``."""
    return next((_type(link, r["relating"]) for r in link.nodes.values()
                 if r["type"] == "IfcRelDefinesByType"
                 and wall in r["related"]), None)


def count(link: BimLink, kind: str) -> int:
    """How many walls have the type ``kind``."""
    return sum(sum(i in link.shown for i in r["related"])
               for r in link.nodes.values()
               if r["type"] == "IfcRelDefinesByType"
               and r["relating"] == kind)


def thickness_of(kind: dict) -> float:
    return sum(lay["thickness"] for lay in kind["layers"])


def _spec(link: BimLink, scene, layers) -> list[dict]:
    for lay in layers:
        link.material(scene, lay["material"], lay["color"])
    return [{k: lay[k] for k in ("material", "thickness", "core")}
            for lay in layers]


def _make_type(link: BimLink, scene, name: str, layers) -> str:
    return link.run("architecture.createWallType",
                    name=_free_name(link, name),
                    layers=_spec(link, scene, layers))["id"]


def _free_name(link: BimLink, name: str, but: str | None = None) -> str:
    """``name``, numbered when a type other than ``but`` has it."""
    taken = {t["name"] for t in types(link) if t["id"] != but}
    free, n = name, 2
    while free in taken:
        free, n = f"{name} ({n})", n + 1
    return free


def current_type(link: BimLink, scene) -> str:
    """The type new walls take, made when the project has none."""
    link.wall_type = next_type(link) or _type_for(link, scene, 0.2)
    return link.wall_type


def next_type(link: BimLink) -> str | None:
    """The type the next wall takes: the last one chosen, else the common
    one; None before the project has it."""
    return (link.wall_type if link.wall_type in link.nodes
            else masonry(link, 0.2))


def current_thickness(scene) -> float:
    """How thick a wall drawn now will be."""
    kind = next_type(scene.bim) if scene.bim is not None else None
    return thickness_of(_type(scene.bim, kind)) if kind else 0.2


def change_type(scene, kind: str, name: str, layers) -> CompoundCommand:
    """The type ``kind`` with another name and other layers, in every wall
    that has it."""
    def work(link, scene):
        mine = link.now(kind)
        link.run("architecture.updateWallType", id=mine,
                 name=_free_name(link, name, mine),
                 layers=_spec(link, scene, layers))
    return CompoundCommand([*_recolored(scene, layers), BimCommand(work)])


def new_type(scene, name: str, layers, walls=()) -> CompoundCommand:
    """A type more, for the ``walls`` (groups) given; with none, for the
    next ones drawn."""
    def work(link, scene):
        kind = _make_type(link, scene, name, layers)
        if walls:
            link.run("architecture.setWallType",
                     ids=[element_id(g) for g in walls], typeId=kind)
        else:
            link.wall_type = kind
        return kind
    return CompoundCommand([*_recolored(scene, layers), BimCommand(work)])


def _recolored(scene, layers) -> list:
    """The document's materials whose colour the layers change."""
    out = {}
    for lay in layers:
        mine = scene.materials.get(lay["material"])
        if mine is not None and mine.color is not None and max(
                abs(a - b) for a, b in zip(mine.color, lay["color"])) > 0.004:
            out[mine.name] = RestampMaterialCommand(mine.name, replace(
                mine, color=tuple(lay["color"][:3])))
    return list(out.values())


def set_type(walls, kind: str) -> BimCommand:
    """The type ``kind`` for the ``walls`` (groups)."""
    return BimCommand(lambda link, _scene: link.run(
        "architecture.setWallType", ids=[element_id(g) for g in walls],
        typeId=kind))


# ---- Walls -------------------------------------------------------------------

def add_wall(a, b, z: float) -> BimCommand:
    """A wall from ``a`` to ``b`` (x, y) on the level at ``z``, up to the
    next one."""
    def work(link, scene):
        storey = link.storey_at(scene, z)
        top = link.top_of(storey)
        return _add(link, a, b, storey, current_type(link, scene),
                    **({"top": top} if top else
                       {"top": "unconnected", "height": TALL}))
    return BimCommand(work)


def _add(link, a, b, storey, kind, **args) -> str:
    return link.run("architecture.addWall", storeyId=storey["id"],
                    typeId=kind, x1=float(a[0]), y1=float(a[1]),
                    x2=float(b[0]), y2=float(b[1]), **args)["id"]


def axis_of(link: BimLink, wall: str):
    """The ends ``(a, b)`` of the wall's axis in plan."""
    props = link.nodes[wall]["props"]
    return np.array(props["start"]), np.array(props["end"])


def split(link: BimLink, wall, point) -> BimCommand:
    """The ``wall`` (its group) in two at the point of its axis nearest
    ``point`` (x, y); its paint, layer and holder are those of both."""
    a, b = axis_of(link, element_id(wall))
    way = b - a
    t = float(np.clip((np.array(point) - a) @ way / (way @ way), 0.0, 1.0))
    at = (a + way * t).round(5).tolist()
    mesh, given = wall.mesh, link.shown[element_id(wall)].given
    matrix = matrix_of(link.home(), wall)

    def then(link, scene, step):
        for i in step.result["ids"]:
            part = link.shown[i].group
            carry_paint(mesh, part.mesh, matrix, given,
                        at=matrix_of(scene, part))
    return BimCommand(lambda link, _scene: link.run(
        "element.split", id=element_id(wall), at=at), then, beside=wall)


def let_go(groups) -> BimCommand:
    """These walls as plain groups: out of the engine and its tables."""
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
                out.append(Block(group, m, layer, paint))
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
    def ring(points):
        return np.array([(p if matrix is None else matrix.map(p)).toTuple()
                         for p in points], dtype=float)
    return [(ring(f.vertices), [ring(h) for h in f.holes or ()])
            for f in mesh.faces]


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


def convert(blocks) -> CompoundCommand:
    """Walls in the place of modelled blocks. ``blocks``: ``[(block, [(wall,
    type id or None)], left)]`` — the :class:`core.wall_trace.Wall` taken
    from each :class:`Block`, their types (None: a masonry type of that
    thickness), and the group of what stays modelled, or None. The blocks
    themselves go to a hidden layer: nothing that was modelled is lost."""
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
                    kind = kinds[thick] = _type_for(link, scene, thick)
                try:
                    i = _place(link, scene, wall, kind, taken)
                except EngineRefused as exc:
                    raise EngineRefused(tr(
                        "Wall {n}: {reason}", n=n,
                        reason=why(str(exc)))) from exc
                made.append((block, wall, i))
        return [i for _b, _w, i in made]

    def then(link, _scene, _step):
        for block, wall, i in made:
            mine = link.shown[i].group
            mine.layer = block.layer
            thick = thickness_of(type_of(link, i))
            carry_paint(block.group.mesh, mine.mesh, block.matrix, (),
                        block.paint,
                        reach=abs(thick - wall.thickness) / 2 + 1e-3)
    hidden = tr("Original model")
    groups = [b.group for b, _w, _l in blocks]
    return CompoundCommand([
        BimCommand(work, then),
        *(InsertGroupCommand(left) for _b, _w, left in blocks if left),
        _RetireCommand(groups),
        AssignLayerCommand(groups, hidden),
        SetLayersVisibleCommand([hidden], False)])


def nominal(thickness: float) -> float:
    """A modelled thickness as walls are named, to the millimetre."""
    return round(thickness, 3)


def _type_for(link, scene, thickness: float) -> str:
    """The project's masonry type of that thickness, made when missing."""
    return masonry(link, thickness) or _make_type(
        link, scene, type_name(thickness), default_layers(thickness))


def masonry(link: BimLink, thickness: float) -> str | None:
    """The project's type with just the layers of :func:`default_layers`,
    whatever its name."""
    def plain(layers):
        return [(lay["material"], round(lay["thickness"], 4), lay["core"])
                for lay in layers]
    wanted = plain(default_layers(thickness))
    return next((t["id"] for t in types(link)
                 if plain(t["layers"]) == wanted), None)


def _place(link, scene, wall, kind: str, taken) -> str:
    # The corner with a wall that stays modelled is all this one's.
    start, end = (0.0 if met is None or id(met) in taken else reach
                  for met, reach in zip(wall.meets, wall.reach))
    storey = link.storey_at(scene, wall.base)
    top = link.level_at(wall.top)
    i = _add(link, (wall.a - wall.along * start).round(4),
             (wall.b + wall.along * end).round(4), storey, kind,
             baseOffset=round(wall.base - storey["z"], 4),
             **({"top": top} if top else
                {"top": "unconnected",
                 "height": round(wall.top - wall.base, 4)}))
    for along, sill, width, height in wall.openings:
        hole = link.run("architecture.addWallOpening", wallId=i,
                        along=round(along + start, 4), sill=round(sill, 4),
                        sillFrom="structural", width=round(width, 4),
                        height=round(height, 4))["id"]
        # The block says nothing of a lintel: none is made up.
        link.run("architecture.updateWallOpening", id=hole, lintel="none")
    return i


def leftover(block: Block, trace, walls):
    """What the ``walls`` taken from a block do not cover, with the groups
    it holds, as a group with its paint; None when that is nothing."""
    from core.group import Group, copy_group
    left = _uncovered(block, trace, walls)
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

def measure(link: BimLink, walls) -> dict:
    """The engine's quantities of the walls together: ``length``, ``area``
    of one side (m²), ``volume``, how many ``openings`` and their area
    (``open``), and ``materials`` — ``[name, m², m³]`` of each, from the
    most volume down. ``painted``: ``[name, m²]`` of what was painted by
    hand on their sides."""
    from core.bim import face_net_area
    out = {"length": 0.0, "area": 0.0, "volume": 0.0, "openings": 0,
           "open": 0.0}
    names = {"Length": "length", "NetSideArea": "area",
             "NetVolume": "volume"}
    for r in link.nodes.values():
        if r["type"] == "IfcRelVoidsElement" and r["relating"] in walls:
            for i in r["related"]:
                hole = link.nodes[i]["props"]
                out["openings"] += 1
                out["open"] += hole["width"] * hole["height"]
    materials: dict = {}
    for sets in link.quantities(list(walls)).values():
        for group in sets:
            values = {q["name"]: q["value"] for q in group["quantities"]}
            if group["name"] == "Qto_WallBaseQuantities":
                for name, key in names.items():
                    out[key] += values.get(name, 0.0)
            elif group["name"] == "Lapin_WallLayerQuantities":
                row = materials.setdefault(group["partName"], [0.0, 0.0])
                row[0] += values.get("NetSideArea", 0.0)
                row[1] += values.get("NetVolume", 0.0)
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


def selected(scene) -> list:
    """The selected groups that are walls of the project."""
    from core.group import Group
    return [g for g in scene.selection if isinstance(g, Group)
            and element_id(g) is not None
            and (g.ifc or {}).get("class") == "IfcWall"]
