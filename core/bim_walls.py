# SPDX-License-Identifier: GPL-3.0-or-later
"""Walls of the BIM engine: their types in layers, drawn or made out of
modelled blocks, split, measured, and let go back into plain groups. Each
function that changes the model returns the command to execute."""
from __future__ import annotations

import numpy as np
from PySide6.QtGui import QMatrix4x4, QVector3D

from core.bim_link import (SAME, BimCommand, BimLink, _Found, carry_paint,
                           element_id)
from core.history import (AssignLayerCommand, CompoundCommand,
                          InsertGroupCommand, SetLayersVisibleCommand)
from core.i18n import tr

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
    return tr("Wall {n} cm", n=f"{thickness * 100:g}")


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
    taken = {t["name"] for t in types(link)}
    free, n = name, 2
    while free in taken:
        free, n = f"{name} ({n})", n + 1
    return link.run("architecture.createWallType", name=free,
                    layers=_spec(link, scene, layers))["id"]


def current_type(link: BimLink, scene) -> str:
    """The type new walls take, made when the project has none."""
    link.wall_type = next_type(link) or _type_for(link, scene, 0.2)
    return link.wall_type


def next_type(link: BimLink) -> str | None:
    """The type the next wall takes: the last one chosen, else the common
    one; None before the project has it."""
    return (link.wall_type if link.wall_type in link.nodes
            else _masonry(link, 0.2))


def current_thickness(scene) -> float:
    """How thick a wall drawn now will be."""
    kind = next_type(scene.bim) if scene.bim is not None else None
    return thickness_of(_type(scene.bim, kind)) if kind else 0.2


def change_type(kind: str, name: str, layers) -> BimCommand:
    """The type ``kind`` with another name and other layers, in every wall
    that has it."""
    def work(link, scene):
        link.run("architecture.updateWallType", id=kind, name=name,
                 layers=_spec(link, scene, layers))
    return BimCommand(work)


def new_type(name: str, layers, walls=()) -> BimCommand:
    """A type more, for the walls (ids) given; with none, for the next ones
    drawn."""
    def work(link, scene):
        kind = _make_type(link, scene, name, layers)
        if walls:
            link.run("architecture.setWallType", ids=list(walls), typeId=kind)
        else:
            link.wall_type = kind
        return kind
    return BimCommand(work)


def set_type(walls, kind: str) -> BimCommand:
    return BimCommand(lambda link, _scene: link.run(
        "architecture.setWallType", ids=list(walls), typeId=kind))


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


def split(link: BimLink, wall: str, point) -> BimCommand:
    """The wall in two at the point of its axis nearest ``point`` (x, y);
    what was painted stays on both."""
    a, b = axis_of(link, wall)
    way = b - a
    t = float(np.clip((np.array(point) - a) @ way / (way @ way), 0.0, 1.0))
    at = (a + way * t).round(5).tolist()
    shown = link.shown[wall]
    mesh, given = shown.group.mesh, shown.given
    from core.bim_link import _marked
    matrix = next(m for g, m, _h in _marked(link.home().groups)
                  if g is shown.group)

    def then(link, _scene, step):
        for i in step.result["ids"]:
            carry_paint(mesh, link.shown[i].group.mesh, matrix, given)
    return BimCommand(lambda link, _scene: link.run(
        "element.split", id=wall, at=at), then)


def let_go(groups) -> BimCommand:
    """These walls as plain groups: out of the engine and its tables."""
    found = _Found()
    found.loose = [(g, element_id(g)) for g in groups]
    return BimCommand(lambda link, scene: link.catch_up(found, ()))


# ---- Out of modelled blocks --------------------------------------------------

def blocks_in(groups) -> list:
    """``(group, world matrix)`` of the modelled pieces of ``groups``: a
    container with nothing of its own stands for what it holds."""
    out = []

    def walk(group, base):
        m = group.xform if base is None else (
            base if group.xform is None else base * group.xform)
        if group.mesh.faces:
            if element_id(group) is None:
                out.append((group, m))
        else:
            for child in group.children or ():
                walk(child, m)
    for group in groups:
        walk(group, None)
    return out


def faces_of(mesh, matrix) -> list:
    """The faces in the world, as :func:`core.wall_trace.trace` reads
    them."""
    def ring(points):
        return np.array([(p if matrix is None else matrix.map(p)).toTuple()
                         for p in points], dtype=float)
    return [(ring(f.vertices), [ring(h) for h in f.holes or ()])
            for f in mesh.faces]


def convert(blocks) -> CompoundCommand:
    """Walls in the place of modelled blocks. ``blocks``: ``[(group, its
    matrix, [(wall, type id or None)], left)]`` — the :class:`core.wall_trace.Wall` taken
    from each, their types (None: a masonry type of that thickness), and
    the group of what stays modelled, or None. The blocks themselves go to
    a hidden layer: nothing that was modelled is lost."""
    made: list = []

    def work(link, scene):
        kinds: dict = {}
        for group, matrix, walls, _left in blocks:
            for wall, kind in walls:
                thick = nominal(wall.thickness)
                if kind is None:
                    kind = kinds.get(thick)
                if kind is None:
                    kind = kinds[thick] = _type_for(link, scene, thick)
                made.append((group, matrix, _place(link, scene, wall, kind)))
        return [i for _g, _m, i in made]

    def then(link, _scene, _step):
        for group, matrix, i in made:
            mine = link.shown[i].group
            mine.layer = group.layer
            carry_paint(group.mesh, mine.mesh, matrix, (), group.material)
    hidden = tr("Original model")
    return CompoundCommand([
        BimCommand(work, then),
        *(InsertGroupCommand(left) for _g, _m, _w, left in blocks if left),
        AssignLayerCommand([g for g, _m, _w, _l in blocks], hidden),
        SetLayersVisibleCommand([hidden], False)])


def nominal(thickness: float) -> float:
    """A modelled thickness as walls are named, to the centimetre."""
    return round(thickness, 2)


def _type_for(link, scene, thickness: float) -> str:
    """The project's masonry type of that thickness, made when missing."""
    return _masonry(link, thickness) or _make_type(
        link, scene, type_name(thickness), default_layers(thickness))


def _masonry(link: BimLink, thickness: float) -> str | None:
    return next((t["id"] for t in types(link)
                 if t["name"] == type_name(thickness)
                 and abs(thickness_of(t) - thickness) < SAME), None)


def _place(link, scene, wall, kind: str) -> str:
    storey = link.storey_at(scene, wall.base)
    top = link.level_at(wall.top)
    i = _add(link, wall.a.round(4), wall.b.round(4), storey, kind,
             baseOffset=round(wall.base - storey["z"], 4),
             **({"top": top} if top else
                {"top": "unconnected",
                 "height": round(wall.top - wall.base, 4)}))
    for along, sill, width, height in wall.openings:
        hole = link.run("architecture.addWallOpening", wallId=i,
                        along=round(along, 4), sill=round(sill, 4),
                        sillFrom="structural", width=round(width, 4),
                        height=round(height, 4))["id"]
        # The block says nothing of a lintel: none is made up.
        link.run("architecture.updateWallOpening", id=hole, lintel="none")
    return i


def leftover(group, matrix, trace, walls):
    """What the ``walls`` taken from a block do not cover, with the groups
    it holds, as a group with its paint; None when that is nothing."""
    from core.group import Group, copy_group
    left = _uncovered(group, matrix, trace, walls)
    kids = [copy_group(c) for c in group.children or ()]
    if left is None and not kids:
        return None
    left = left or Group()
    left.name, left.layer = group.name, group.layer
    if kids:
        for kid in kids:
            kid.xform = ((matrix or QMatrix4x4())
                         * (kid.xform or QMatrix4x4()))
        left.adopt(kids)
        left.component = False
    return left


def _uncovered(group, matrix, trace, walls):
    import shapely
    from shapely.ops import unary_union

    from core.group import Group
    from core.mesh import Mesh
    from core.solids import SUBTRACT, SolidError, is_solid, run
    if trace.sloped and walls and is_solid(group):
        # Slopes stay as they were modelled: the walls taken out of it.
        rest = Group(group.mesh)
        rest.xform, rest.material = matrix, group.material
        for wall in walls:
            box = Group(Mesh())
            _prism(box.mesh, wall.outline, wall.base, wall.top)
            try:
                rest = run(SUBTRACT, [box, rest])[1][0]
            except SolidError as exc:
                if str(exc) == "empty":
                    return None
        return rest
    skipped = [w for w in trace.walls if w not in walls]
    layers = []
    for z0, z1, shape in trace.cuts:
        z = (z0 + z1) / 2
        rest = [p for a, b, p in trace.pieces if (a, b) == (z0, z1)]
        for wall in skipped:
            if wall.base < z < wall.top:
                rest.append(shape.intersection(wall.outline))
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
    carry_paint(group.mesh, mesh, matrix, (), group.material)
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
