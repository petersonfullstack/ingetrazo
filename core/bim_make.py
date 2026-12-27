# SPDX-License-Identifier: GPL-3.0-or-later
"""The BIM engine's elements made one by one, as the tools of the
Architecture and Structure tabs do, and made **by face**: a wall behind a
modelled vertical face, a floor on a level one, a roof on a sloped or a level
one. Each function returns the command to execute; its ``result`` is the id of
what it made, or a list of them."""
from __future__ import annotations

from dataclasses import replace

import numpy as np

from core import bim_types
from core.bim_engine import EngineRefused
from core.bim_link import BimCommand, BimLink, number
from core.bim_walls import (LEAN, Block, convert, plumb, read, remains,
                            type_for)
from core.history import (CompoundCommand, DeleteGroupCommand,
                          ReplaceGroupMeshCommand, SnapshotMutation)
from core.i18n import tr


def _points(points) -> list:
    return [[round(float(x), 5), round(float(y), 5)] for x, y in points]


def floor(points, z: float, category: str = "floor") -> BimCommand:
    """A floor (or a ceiling) with that outline (x, y) on the level at
    ``z``."""
    def work(link, scene):
        level = link.level_at(scene, z)
        return link.id_of(link.run(
            f"{category}_create", level=level["id"],
            type=bim_types.next_type(link, category),
            boundary=_points(points),
            offset=round(z - level["z"], 5) if category == "floor"
            else None)["id"])
    return BimCommand(work)


def _walled(link, scene, z: float) -> dict:
    """The level at ``z``, or the first one under it that has walls: a click
    on top of them is of the storey they stand on."""
    here = link.level_at(scene, z)
    with_walls = {row["level"] for row in link.project["elements"].values()
                  if row["category"] == "wall"}
    under = [lv for lv in link.levels()
             if lv["id"] in with_walls and lv["z"] <= here["z"] + 1e-3]
    return max(under, key=lambda lv: lv["z"], default=here)


def floor_inside_walls(z: float, category: str = "floor") -> BimCommand:
    """A floor or a ceiling over the whole loop of walls of the level."""
    def work(link, scene):
        return link.id_of(link.run(
            f"{category}_create", level=_walled(link, scene, z)["id"],
            type=bim_types.next_type(link, category), from_walls=True)["id"])
    return BimCommand(work)


def roof(points, z: float, slope: float = 0.35,
         overhang: float = 0.5) -> BimCommand:
    """A two-sloped roof over that outline (x, y), its foot at ``z``."""
    def work(link, scene):
        level = link.level_at(scene, z)
        made = link.run("roof_create", level=level["id"],
                        type=bim_types.next_type(link, "roof"),
                        boundary=_points(points), overhang=overhang,
                        offset=round(z - level["z"], 5))["id"]
        if slope:
            wide = np.ptp(np.array(points, dtype=float), axis=0)
            link.run("element_set", id=made, params={"shape": {"Gable": {
                "slope": slope,
                "ridge_deg": 0.0 if wide[0] >= wide[1] else 90.0}}})
        return link.id_of(made)
    return BimCommand(work)


def roof_over_walls(z: float, slope: float = 0.35) -> BimCommand:
    """A roof over the loop of walls of the level at ``z``, on top of the
    tallest."""
    def work(link, scene):
        made = link.run("roof_create", level=_walled(link, scene, z)["id"],
                        type=bim_types.next_type(link, "roof"),
                        from_walls=True)
        foot = np.array(made["params"]["footprint"])
        wide = np.ptp(foot, axis=0)
        link.run("element_set", id=made["id"], params={"shape": {"Gable": {
            "slope": slope,
            "ridge_deg": 0.0 if wide[0] >= wide[1] else 90.0}}})
        return link.id_of(made["id"])
    return BimCommand(work)


def opening(category: str, wall: int, at) -> BimCommand:
    """A door, a window or a plain opening in the ``wall`` (the engine's
    number) at the point nearest ``at`` (x, y)."""
    def work(link, scene):
        return link.id_of(link.run(
            {"wallopening": "wall_opening"}.get(category, category)
            + "_create", wall=wall, point=_points([at])[0],
            type=bim_types.next_type(link, category))["id"])
    return BimCommand(work)


def room(at, z: float, name: str | None = None) -> BimCommand:
    """The room the walls close round ``at`` (x, y)."""
    def work(link, scene):
        return link.id_of(link.run(
            "room_create", level=link.level_at(scene, z)["id"], name=name,
            point=_points([at])[0])["id"])
    return BimCommand(work)


# ---- By face -----------------------------------------------------------------

def ring_of(face, matrix) -> np.ndarray:
    """The outline of a modelled ``face`` in the world, ``(N, 3)``."""
    return np.array([(p if matrix is None else matrix.map(p)).toTuple()
                     for p in face.vertices], dtype=float)


def normal_of(ring: np.ndarray) -> np.ndarray:
    n = np.cross(ring - ring[0], np.roll(ring, -1, 0) - ring[0]).sum(0)
    return n / (np.linalg.norm(n) or 1.0)


def kinds_for(ring: np.ndarray) -> tuple:
    """What may be made on a face: its first is the likely one."""
    up = abs(normal_of(ring)[2])
    if up < 0.05:
        return ("wall",)
    if up > 0.999:
        return ("floor", "roof", "ceiling")
    return ("roof",)


def leaning(ring: np.ndarray) -> bool:
    """Whether a face past :func:`kinds_for` may be the side of a mass that
    leans with the ground."""
    return 0.05 <= abs(normal_of(ring)[2]) < LEAN


def upright_ring(face, mesh, blocks) -> np.ndarray:
    """:func:`ring_of` the face with its mass stood upright."""
    piece = mesh.faces if blocks else _piece_of(mesh, face)
    return ring_of(face, plumb(piece, blocks[0].matrix if blocks else None))


#: A piece no thicker than this (metres) is a wall or a slab already.
THIN = 0.6


def by_face(category: str, face, mesh, blocks=(),
            every: bool = False) -> CompoundCommand:
    """An element in the place of ``face`` — with ``every``, of all those of
    its kind in the same object — of the modelled ``mesh``
    — loose, or that of ``blocks`` (:class:`core.bim_walls.Block`): every copy
    of a component gets its own. Walls stand behind the face, their outside
    on it; floors have their top on it; roofs lie on it. A face of a piece
    that already is a wall or a slab takes the whole of it, with its
    thickness and its openings. A mass that leans with the ground it was drawn
    on is stood upright first, so that each has its height. What was modelled
    there goes. All of them, or none."""
    piece = mesh.faces if blocks else _piece_of(mesh, face)
    upright = None if blocks else plumb(piece, None)
    blocks = [replace(b, matrix=plumb(piece, b.matrix)) for b in blocks]
    faces = [face]
    if every:
        matrix = blocks[0].matrix if blocks else upright
        kind = kinds_for(ring_of(face, matrix))[0]
        faces = [f for f in piece if kinds_for(ring_of(f, matrix))[0] == kind]
    if category == "wall":
        found = _as_walls(face, mesh, piece, blocks, every, upright)
        if found is not None:
            return found
    todo, gone = [], []
    for block in blocks or (None,):
        matrix = block.matrix if block is not None else upright
        seen = []
        for face in faces:
            if face in seen:
                continue
            ring = ring_of(face, matrix)
            thick, rest = _other_side(mesh, face, ring, matrix)
            if rest and category != "wall":
                ring = max((ring, ring_of(rest[0], matrix)),
                           key=lambda r: r[:, 2].mean())
            todo.append((ring, thick))
            seen += [face, *(f for f in rest if f not in seen)]
        gone = seen

    def work(link, scene):
        make = {"wall": _wall, "floor": _slab, "ceiling": _slab,
                "roof": _roof}[category]
        made = []
        for ring, thick in todo:
            kind = (type_for(link, scene, thick, category)
                    if thick and category != "ceiling"
                    else bim_types.next_type(link, category))
            made.append(make(link, scene, ring, category, kind))
            _join(link, made[-1], ring, category)
        return made
    return CompoundCommand([BimCommand(work), *_without(mesh, blocks, gone)])


def _without(mesh, blocks, gone, instead=()) -> list:
    """The commands that take the faces ``gone`` out of what was modelled
    (``instead`` in their place), and with its last one the object itself."""
    if blocks and len(gone) == len(mesh.faces) and not any(
            b.group.children for b in blocks):
        return [DeleteGroupCommand(b.group) for b in blocks]

    def take(_scene) -> None:
        for f in gone:
            edges = [mesh.find_edge(a, b) for loop in (f.loop, *f.hole_loops)
                     for a, b in zip(loop, loop[1:] + loop[:1])]
            mesh.remove_face(f)
            for e in edges:
                if e is not None and not e.faces and e in mesh.edges:
                    mesh.remove_edge(e)
        _copy_faces(instead, mesh)
        mesh.prune_orphan_vertices()
    return [SnapshotMutation(take, mesh)]


def _piece_of(mesh, face) -> list:
    """The faces that hang together with ``face`` by their edges."""
    found, todo = {id(face): face}, [face]
    while todo:
        f = todo.pop()
        for loop in (f.loop, *f.hole_loops):
            for a, b in zip(loop, loop[1:] + loop[:1]):
                edge = mesh.find_edge(a, b)
                for other in edge.faces if edge is not None else ():
                    if id(other) not in found:
                        found[id(other)] = other
                        todo.append(other)
    return list(found.values())


def _as_walls(face, mesh, piece, blocks, every,
              upright) -> CompoundCommand | None:
    """The modelled wall the ``face`` is a side of (``every``: all those of
    its object), as a wall; None when there is none there."""
    from core.group import Group, transformed_mesh
    from core.mesh import Mesh
    from core.wall_trace import NotAWall
    loose = not blocks
    if loose:                             # as a block of its own, for reading
        apart = Mesh()
        _copy_faces(piece, apart)
        blocks = [Block(Group(apart), upright, None, None)]
    out, left = [], None
    for k, block in enumerate(blocks):
        try:
            trace = read(replace(block, group=Group(block.group.mesh)))
        except NotAWall:
            return None
        wall = _wall_at(trace.walls, ring_of(face, block.matrix))
        if wall is None:
            return None
        walls = trace.walls if every else [wall]
        out.append((block, [(w, None) for w in walls], None))
        if k == 0:
            left = remains(block, trace, walls)
    if loose:                             # what stays modelled stays loose
        return convert(out, _without(mesh, (), piece,
                                     left.mesh.faces if left else ()))
    # The object goes on being itself, with the rest: a component's copies go
    # on sharing it.
    if left is None:
        rest = Mesh()
    elif blocks[0].matrix is None:
        rest = left.mesh
    else:
        rest = transformed_mesh(left.mesh, blocks[0].matrix.inverted()[0])
    return convert(out, [
        ReplaceGroupMeshCommand(b.group, rest) if left or b.group.children
        else DeleteGroupCommand(b.group) for b in blocks])


def _copy_faces(faces, mesh) -> None:
    for f in faces:
        made = mesh.add_face(f.vertices, f.holes)
        if made is not None:
            made.attrs = dict(f.attrs)


def _wall_at(walls, ring):
    """The traced wall that has the face ``ring`` for a side."""
    n, middle = normal_of(ring)[:2], ring.mean(0)
    return next((w for w in walls if abs(
        abs(n @ (-w.along[1], w.along[0])) - 1) < 1e-3
        and abs(abs((middle[:2] - w.a) @ n) - w.thickness / 2) < 5e-3
        and -0.01 < (middle[:2] - w.a) @ w.along < w.length + 0.01
        and w.base < middle[2] < w.top), None)


def _join(link: BimLink, new: str, ring, category: str) -> None:
    """Where a wall meets a slab or a roof the slab goes through: they do not
    fill the same place twice."""
    meets = ("floor", "roof") if category == "wall" else ("wall",)
    low, high = ring.min(0) - THIN, ring.max(0) + THIN
    for i, shown in link.shown.items():
        if (link.row(i)["category"] not in meets or not len(shown.points)
                or (shown.points.max(0) < low).any()
                or (shown.points.min(0) > high).any()):
            continue
        try:
            link.run("geometry_join", first=number(i), second=number(new))
        except EngineRefused:             # they do not touch
            pass


def _other_side(mesh, face, ring, matrix) -> tuple:
    """``(thickness, [the face at its back, those between them])`` of a
    modelled piece with two equal sides; ``(None, [])`` for a face of a
    volume."""
    n = normal_of(ring)
    area, middle = face.area(), ring.mean(0)
    for other in mesh.faces:
        if other is face or abs(other.area() - area) > 0.02 * area:
            continue
        back = ring_of(other, matrix)
        gap = back.mean(0) - middle
        deep = abs(float(gap @ n))
        if (normal_of(back) @ n > -0.999 or not 0.02 < deep < THIN
                or np.linalg.norm(gap - n * (gap @ n)) > 0.02):
            continue
        corners = {*face.loop, *other.loop}
        return round(deep, 4), [other, *(
            f for f in mesh.faces if f is not face and f is not other
            and corners.issuperset(f.loop))]
    return None, []


def _wall(link: BimLink, scene, ring, _category, kind: int) -> str:
    """A wall whose finished outside is the vertical face ``ring``, up its
    height; one that is no upright rectangle keeps its outline."""
    n = normal_of(ring)
    # Seen from outside, exterior at the left of the way: end to start.
    way = np.array((n[1], -n[0]))
    way /= np.linalg.norm(way)
    along = ring[:, :2] @ way
    low, high = ring[:, 2].min(), ring[:, 2].max()
    a = ring[along.argmin(), :2]
    b = a + way * float(np.ptp(along))
    level = link.level_at(scene, low)
    top = next((lv["id"] for lv in link.levels()
                if lv["id"] in link.level_ids.values()
                and abs(lv["z"] - high) < 1e-3), None)
    square = len(ring) == 4 and all(
        min(abs(z - low), abs(z - high)) < 1e-4 for z in ring[:, 2])
    profile = None if square else [
        {"kind": "line", "start": p, "end": q} for p, q in _sides(
            np.stack([along - along.min(), ring[:, 2] - low], 1))]
    return link.id_of(link.run(
        "wall_create", level=level["id"], start=a.round(5).tolist(),
        end=b.round(5).tolist(), location_line="FinishExterior",
        type=kind, profile=profile,
        base_offset=round(float(low) - level["z"], 5),
        top_level=top if square else None,
        height=None if top and square else round(float(high - low), 4))["id"])


def _sides(points) -> list:
    rows = points.round(5).tolist()
    return list(zip(rows, rows[1:] + rows[:1]))


def _slab(link: BimLink, scene, ring, category, kind: int) -> str:
    z = float(ring[:, 2].mean())
    level = link.level_at(scene, z)
    return link.id_of(link.run(
        f"{category}_create", level=level["id"], boundary=_points(ring[:, :2]),
        type=kind, offset=round(z - level["z"], 5))["id"])


def _roof(link: BimLink, scene, ring, _category, kind: int) -> str:
    """A flat roof on a level face; on a sloped one, a roof with that one
    slope."""
    n = normal_of(ring)
    n = n if n[2] > 0 else -n
    low = float(ring[:, 2].min())
    level = link.level_at(scene, low)
    made = link.run("roof_create", level=level["id"], overhang=0.0,
                    boundary=_points(ring[:, :2]), type=kind,
                    offset=round(low - level["z"], 5))["id"]
    if n[2] < 0.999:
        rise = float(np.hypot(n[0], n[1]) / n[2])
        link.run("element_set", id=made, params={"shape": {"Shed": {
            "slope": round(rise, 6), "direction_deg": round(float(
                np.degrees(np.arctan2(-n[1], -n[0]))) % 360, 5)}}})
    return link.id_of(made)


def attach_tops(walls, to: int) -> BimCommand:
    """The tops of the ``walls`` (the engine's numbers) taken up to the roof,
    the ceiling or the floor ``to``."""
    return BimCommand(lambda link, _scene: link.run(
        "wall_attach", ids=list(walls), top=to))


def name_of(category: str) -> str:
    """What the tools and the panels call a category."""
    return {"wall": tr("Wall"), "floor": tr("Floor"),
            "ceiling": tr("Ceiling"), "roof": tr("Roof"),
            "column": tr("Column"), "beam": tr("Beam"), "door": tr("Door"),
            "window": tr("Window"), "wallopening": tr("Opening"),
            "room": tr("Room")}[category]
