# SPDX-License-Identifier: GPL-3.0-or-later
"""The document's BIM side: walls, slabs… kept by the BIM engine
(:mod:`core.bim_engine`) and shown here as groups.

Each element lives once, in the engine. The model shows it as a group whose
``ext["bim"]`` names it; the group's mesh is the engine's drawing of it and
is replaced whenever the element changes. The engine's project travels in
the ``.igz`` (:data:`MEMBER`), and the engine itself is started by the
first thing that needs it, so a document opened to look at, or modelled
freely, never does.

**One undo.** A change is one :class:`BimCommand`: one step in the engine,
one in the history. What it did to the groups is kept with it, so undoing
puts back the very groups it found instead of drawing them again.

**What other tools do** to those groups is followed after each command
(:func:`follow`, like :mod:`core.terrain_platform`), in the same undo step:
a wall erased, moved, turned or copied is so in the engine, and a level
raised takes its walls with it. A wall whose shape was edited by hand is
no longer the engine's: it stays as a plain group, and the history says so.

**An engine that stops** is started again and told everything it had been
told since the document was opened (``_journal``), undone steps included."""
from __future__ import annotations

import base64
import math
from concurrent.futures import Future
from threading import Thread

import numpy as np
from PySide6.QtGui import QVector3D

from core.bim_engine import Engine, EngineError, EngineRefused, find_engine
from core.history import Command, CommandRejected
from core.i18n import tr

#: The engine's project inside the document.
MEMBER = "bim/project.lapin"
#: The ``ext`` key of a group that shows an element.
KEY = "bim"
#: The height of a level nothing stands above (metres).
TOP_HEIGHT = 3.0
#: A wall goes up to the first level at least this far above its own: a
#: pavement 10 cm over the ground is no ceiling.
LEAST_STOREY = 1.8
#: Two shapes closer than this (metres) are the same.
SAME = 2e-4


def of(scene) -> "BimLink":
    """The document's link, made when it has none."""
    if scene.bim is None:
        scene.bim = BimLink()
    return scene.bim


def attach(scene, package: bytes | None) -> None:
    """The document just loaded came with ``package`` (None: without one)."""
    close(scene)
    if package:
        scene.bim = BimLink(package)
        scene.bim.adopt(scene)


def close(scene) -> None:
    if scene.bim is not None:
        scene.bim.close()
        scene.bim = None


def element_id(group) -> str | None:
    mark = (getattr(group, "ext", None) or {}).get(KEY)
    return mark["id"] if mark else None


def follow(scene, cmd) -> list:
    """After ``cmd``: what it did to the groups of elements, or to the
    levels, done in the engine too. The commands come back applied, for the
    history to fold into the same undo step."""
    link = scene.bim
    if link is None or isinstance(cmd, BimCommand) or not link.has_project:
        return []
    work = link.pending(scene)
    if work is None:
        return []
    step = BimCommand(work)
    step.do(scene)
    return [step]


# ---- Geometry ----------------------------------------------------------------

def _points(mesh, matrix) -> np.ndarray:
    """The mesh's vertices in the world, in the mesh's own order."""
    out = np.array([v.position.toTuple() for v in mesh.vertices],
                   dtype=float).reshape(-1, 3)
    if matrix is not None:
        m = np.array(matrix.data(), dtype=float).reshape(4, 4).T
        out = out @ m[:3, :3].T + m[:3, 3]
    return out


def rigid(before: np.ndarray, after: np.ndarray):
    """``(angle, (x, y, z))``: the turn about the vertical (degrees, round
    the origin) and the shift that take ``before`` to ``after``; None when
    no such pair does."""
    if before.shape != after.shape or not len(before):
        return None
    a, b = before.mean(0), after.mean(0)
    p, q = before - a, after - b
    angle = math.atan2(float((p[:, 0] * q[:, 1] - p[:, 1] * q[:, 0]).sum()),
                       float((p[:, 0] * q[:, 0] + p[:, 1] * q[:, 1]).sum()))
    c, s = math.cos(angle), math.sin(angle)
    turn = np.array(((c, -s, 0.0), (s, c, 0.0), (0.0, 0.0, 1.0)))
    if np.abs(p @ turn.T - q).max() > SAME:
        return None
    # The model keeps 32-bit coordinates: their noise stays out of the
    # engine, or a wall moved by 2 m would stand at 1.99999997.
    shift = b - turn @ a
    return round(math.degrees(angle), 5), tuple(
        round(float(x), 5) for x in shift)


def _mesh_of(parts, look):
    """The group's mesh out of the engine's triangles: each part's flat
    faces whole again, the faces two layers share left out, and the lines
    between layers on one plane softened."""
    from core.mesh import Mesh
    from formats.fuse import fuse_coplanar_loops
    faces = []
    for part in parts:
        xyz = part["positions"].reshape(-1, 3).astype(float).round(6)
        pts = [QVector3D(*p) for p in xyz.tolist()]
        loops = [([pts[i] for i in t], None)
                 for t in part["indices"].reshape(-1, 3).tolist()]
        attrs = look(part)
        for outer, holes, _none, _loops in fuse_coplanar_loops(loops):
            faces.append((outer, holes, attrs))

    def corners(outer):
        return frozenset((round(p.x(), 4), round(p.y(), 4), round(p.z(), 4))
                         for p in outer)
    times: dict = {}
    for outer, holes, _attrs in faces:
        if not holes:
            times[corners(outer)] = times.get(corners(outer), 0) + 1
    mesh = Mesh()
    for outer, holes, attrs in faces:
        if holes or times[corners(outer)] == 1:
            mesh.add_face(outer, holes or None).attrs.update(attrs)
    for e in mesh.edges:
        if len(e.faces) == 2:
            a, b = e.faces
            e.soft = QVector3D.dotProduct(a.normal(), b.normal()) > 0.9999
    return mesh


# ---- One change --------------------------------------------------------------

class BimCommand(Command):
    """``work(link, scene)`` — calls of :meth:`BimLink.run` — as one step of
    the engine and of the history. What ``work`` returned is ``result``."""

    def __init__(self, work) -> None:
        self._work = work
        self.result = None
        #: Whether the engine has a step for it: a change of nothing has none.
        self._stepped = False
        #: ``(group, before, after)`` of each group it changed.
        self._changes: list = []
        self._materials: tuple = ()
        #: The elements the model showed before and after it.
        self._shown: list = []

    def do(self, scene) -> None:
        link = of(scene)
        if self._work is not None:
            link.change(scene, self, self._work)
            self._work = None
            return
        if self._stepped:
            link.step("doc.redo")
        scene.materials.update(self._materials)
        for group, before, after in self._changes:
            _put(scene, group, before, after)
        link.show_again(self._shown[1])
        scene.version += 1

    def undo(self, scene) -> None:
        link = of(scene)
        if self._stepped:
            link.step("doc.undo")
        for group, before, after in reversed(self._changes):
            _put(scene, group, after, before)
        for name, _material in self._materials:
            scene.materials.pop(name, None)
        link.show_again(self._shown[0])
        scene.version += 1


def _state(scene, group):
    """Where ``group`` is and what it is made of; None out of the model."""
    from core.history import group_owner_list
    owner = group_owner_list(scene, group)
    if owner is None:
        return None
    return (owner, owner.index(group), group.mesh, group.xform, group.ext,
            group.ifc)


def _put(scene, group, now, then) -> None:
    """``group`` from the state ``now`` to the state ``then``."""
    if then is None:
        now[0].remove(group)
        scene.selection.discard(group)
        return
    owner, index, group.mesh, group.xform, group.ext, group.ifc = then
    if now is None:
        owner.insert(min(index, len(owner)), group)


class _Shown:
    """An element as the model shows it: its group, and where that was when
    the engine last drew it or was told of it."""

    __slots__ = ("group", "key", "points")

    def __init__(self, group, matrix) -> None:
        self.group = group
        self.key = _place_key(group, matrix)
        self.points = _points(group.mesh, matrix)


def _place_key(group, matrix):
    return (id(group.mesh), group.mesh._mut_serial,
            None if matrix is None else tuple(matrix.data()))


class BimLink:
    def __init__(self, package: bytes | None = None) -> None:
        #: The engine's project as last read or written.
        self._package = package
        #: The project the journal starts from.
        self._opened = package
        #: Whether the engine's project is newer than ``_package``.
        self._stale = False
        self._engine: Engine | None = None
        self._starting: Future | None = None
        self._journal: list = []
        #: ``{id: node}``: levels, types, materials and elements.
        self.nodes: dict = {}
        #: ``{id: _Shown}``: the elements in the model.
        self.shown: dict = {}
        #: Every ``{"id": …}`` handed to a group.
        self._marks: list = []
        #: The engine's levels as it opened, the lowest first.
        self._first: list = []
        #: The document's levels as saved: the engine has them too.
        self._saved_levels: list = []
        #: What :meth:`_catch_up` has to do to the groups, once the engine
        #: took its part.
        self._after = None

    # ---- the engine -----------------------------------------------------------
    @property
    def has_project(self) -> bool:
        return self._package is not None or self._engine is not None

    def close(self) -> None:
        if self._starting is not None:
            # One still coming up closes itself, whenever that is.
            self._starting.add_done_callback(
                lambda f: f.exception() or f.result().close())
            self._starting = None
        if self._engine is not None:
            self._engine.close()
            self._engine = None

    def warm(self) -> None:
        """Start the engine behind the user's back: a tool that will need it
        was picked."""
        if self._engine is not None or self._starting is not None:
            return
        self._starting = Future()

        def start(future):
            try:
                folder = find_engine()
                if folder is None:
                    raise EngineError(tr("The BIM engine is not installed"))
                engine = Engine(folder)
                _rehearse(engine)
                future.set_result(engine)
            except (EngineError, EngineRefused) as exc:
                future.set_exception(exc)
        Thread(target=start, args=(self._starting,), daemon=True).start()

    def _open(self) -> None:
        if self._engine is not None:
            self.close()
        self.warm()
        starting, self._starting = self._starting, None
        engine = starting.result()
        engine.call("doc.undoLimit", limit=0)
        if self._opened is None:
            engine.call("project.new", storeys=[
                {"name": tr("Ground floor"), "elevation": 0.0,
                 "height": TOP_HEIGHT}])
        else:
            engine.call("project.openBytes", name="project.lapin",
                        data=base64.b64encode(self._opened).decode())
        self._engine = engine
        self.nodes = {}
        self._read(engine.take_diffs())
        self._first = [s["id"] for s in self.storeys()]

    def _ready(self) -> None:
        if self._engine is None:
            self._open()
        elif not self._engine.alive:
            self._replay()

    def _replay(self) -> None:
        """A stopped engine again, as it was: every call made since the
        document was opened, with the names this time gives."""
        journal, self._journal = self._journal, []
        first = self._first
        self._open()
        renamed = dict(zip(first, self._first))

        def rename(v):
            if isinstance(v, dict):
                return {k: rename(x) for k, x in v.items()}
            if isinstance(v, list):
                return [rename(x) for x in v]
            return renamed.get(v, v) if isinstance(v, str) else v

        def pair(a, b):
            if isinstance(a, dict) and isinstance(b, dict):
                for k in a:
                    pair(a[k], b.get(k))
            elif isinstance(a, list) and isinstance(b, list):
                for x, y in zip(a, b):
                    pair(x, y)
            elif isinstance(a, str) and isinstance(b, str) and a != b:
                renamed[a] = b
        for method, params, result in journal:
            pair(result, self._call(method, **rename(params)))
        self._read(self._engine.take_diffs())
        for mark in self._marks:
            mark["id"] = renamed.get(mark["id"], mark["id"])
        self.shown = {renamed.get(i, i): s for i, s in self.shown.items()}
        if any(i not in self.nodes for i in self.shown):
            raise EngineError(tr("The project could not be opened again"))

    def _call(self, method: str, **params):
        result = self._engine.call(method, **params)
        self._journal.append((method, params, result))
        return result

    def run(self, command: str, **args):
        """One of the engine's commands, inside a :class:`BimCommand`."""
        return self._call("doc.execute", command=command, args=args)

    def ask(self, query: str, **args):
        """One of the engine's queries."""
        self._ready()
        return self._engine.call("doc.query", name=query, args=args)

    def step(self, method: str) -> None:
        """The engine's undo or redo of one step."""
        self._ready()
        self._call(method)
        self._read(self._engine.take_diffs())
        self._stale = True

    def package(self) -> bytes | None:
        """The project as it is now, for the document being written."""
        if self._stale:
            self._ready()
            answer = self._engine.call("project.saveBytes",
                                       name="project.lapin")
            self._engine.take_diffs()
            self._package = base64.b64decode(answer["data"])
            self._stale = False
        return self._package

    def _read(self, diffs) -> dict:
        """The nodes brought up to date; ``{id: drawing or None}`` of what
        is drawn differently now."""
        drawn: dict = {}
        for d in diffs:
            for n in d.get("nodes") or ():
                self.nodes[n["id"]] = n
            for i in d.get("removedNodes") or ():
                self.nodes.pop(i, None)
            for r in d.get("render") or ():
                drawn[r["nodeId"]] = r
            for i in d.get("renderRemoved") or ():
                drawn[i] = None
        return drawn

    # ---- a change -------------------------------------------------------------
    def change(self, scene, step: BimCommand, work) -> None:
        """Run ``work`` as one step of the engine and show what it did."""
        known = set(scene.materials)
        shown = self._shown_now()
        try:
            self._ready()
            before = self._engine.call("doc.history")["undoCount"]
            self._call("doc.begin", label="IngeTrazo")
            try:
                self._sync_levels(scene)
                self._sync_materials(scene)
                step.result = work(self, scene)
            except BaseException:
                for name in set(scene.materials) - known:
                    del scene.materials[name]
                if self._engine.alive:
                    self._call("doc.rollback")
                    self._read(self._engine.take_diffs())
                raise
            self._call("doc.commit")
            step._stepped = (self._engine.call("doc.history")["undoCount"]
                             > before)
        except (EngineError, EngineRefused) as exc:
            raise CommandRejected(tr("BIM engine: {reason}",
                                     reason=exc)) from exc
        drawn = self._read(self._engine.take_diffs())
        self._stale = True
        if self._after is not None:
            self._after(step)
            self._after = None
        for i, drawing in drawn.items():
            self._show(scene, step, i, drawing)
        step._shown = [shown, self._shown_now()]
        step._materials = tuple((n, m) for n, m in scene.materials.items()
                                if n not in known)
        scene.version += 1

    # ---- levels ---------------------------------------------------------------
    def storeys(self) -> list[dict]:
        """The engine's levels, the lowest first: ``id``, ``name``, ``z``."""
        return sorted(({"id": i, "name": n["name"],
                        "z": float(n["props"]["elevation"])}
                       for i, n in self.nodes.items()
                       if n["type"] == "IfcBuildingStorey"),
                      key=lambda s: s["z"])

    def storey_at(self, z: float) -> dict:
        """The level ``z`` stands on: the highest not above it, or the
        lowest of all."""
        all_ = self.storeys()
        return next((s for s in reversed(all_) if s["z"] <= z + SAME),
                    all_[0])

    def top_of(self, storey) -> str | None:
        """The level a wall on ``storey`` goes up to."""
        return next((s["id"] for s in self.storeys()
                     if s["z"] >= storey["z"] + LEAST_STOREY), None)

    @staticmethod
    def _wanted_levels(scene) -> list:
        from core import levels
        return [(lv["name"], round(lv["z"], 6))
                for lv in reversed(levels.levels_of(scene))]

    def _level_changes(self, scene) -> tuple:
        """What the engine's levels lack to be the document's: ``(changes,
        new ones, the ones to take away)``. A level is known by its height,
        else by its name, else by being the only one left."""
        rest = self._wanted_levels(scene)
        if not rest:
            return [], [], []
        have, changes = self.storeys(), []
        for same in (lambda s, lv: abs(s["z"] - lv[1]) < SAME,
                     lambda s, lv: s["name"] == lv[0],
                     lambda s, lv: len(have) == len(rest) == 1):
            for lv in list(rest):
                s = next((s for s in have if same(s, lv)), None)
                if s is None:
                    continue
                have.remove(s)
                rest.remove(lv)
                new = {k: v for k, v, old in (("name", lv[0], s["name"]),
                                              ("elevation", lv[1], s["z"]))
                       if (v != old if k == "name" else abs(v - old) > SAME)}
                if new:
                    changes.append((s["id"], new))
        # A level taken off the list stays in the engine while something
        # stands on it.
        used = ({n.get("storeyId") for n in self.nodes.values()}
                if have else ())
        return changes, rest, [s["id"] for s in have if s["id"] not in used]

    def _sync_levels(self, scene) -> None:
        changes, new, empty = self._level_changes(scene)
        for i, change in changes:
            self.run("storey.update", id=i, **change)
        for name, z in new:
            self.run("storey.create", name=name, elevation=z,
                     height=TOP_HEIGHT)
        if empty:
            self.run("element.delete", ids=empty)
        self._read(self._engine.diffs)

    # ---- materials ------------------------------------------------------------
    def _sync_materials(self, scene) -> None:
        """A material of the document with the engine's name gives it its
        colour."""
        for i, n in list(self.nodes.items()):
            mine = (scene.materials.get(n["name"])
                    if n["type"] == "IfcMaterial" else None)
            if mine is None or mine.color is None:
                continue
            color = _hex(mine.color)
            if n["props"].get("color") != color:
                self.run("material.update", id=i, color=color)

    def material(self, scene, name: str, color) -> str:
        """The engine's material ``name`` (its id), made when it has none;
        the document gets it too, with ``color`` when it is new to it."""
        from core.materials import Material
        mine = scene.materials.get(name)
        if mine is None:
            mine = scene.materials[name] = Material(name, tuple(color))
        found = next((i for i, n in self.nodes.items()
                      if n["type"] == "IfcMaterial" and n["name"] == name),
                     None)
        if found is None:
            found = self.run("material.create", name=name,
                             color=_hex(mine.color or color))["id"]
        return found

    # ---- showing --------------------------------------------------------------
    def adopt(self, scene) -> None:
        """The groups of a loaded document that show elements."""
        self._saved_levels = self._wanted_levels(scene)
        for group, matrix in _marked(scene):
            self._marks.append(group.ext[KEY])
            self.shown[element_id(group)] = _Shown(group, matrix)

    def _shown_now(self) -> list:
        """The elements shown, by their marks: an id may be another after
        the engine started again."""
        return [(s.group.ext[KEY], s) for s in self.shown.values()]

    def show_again(self, shown: list) -> None:
        self.shown = {mark["id"]: s for mark, s in shown}

    def _look(self, scene, part) -> dict:
        """The paint of one of the engine's parts: the document's material
        of that name, or the engine's colour."""
        node = self.nodes.get(part.get("material"))
        name = node["name"] if node else part.get("name")
        mine = scene.materials.get(name)
        if mine is not None:
            return mine.face_attrs()
        color = part["color"].lstrip("#")
        return {"color": tuple(int(color[k:k + 2], 16) / 255
                               for k in (0, 2, 4))}

    def _show(self, scene, step: BimCommand, i: str, drawing) -> None:
        from core.bim import tag_group
        from core.group import Group
        shown = self.shown.get(i)
        parts = [p for p in (drawing or {}).get("parts") or ()
                 if len(p["indices"])]
        if not parts:
            if shown is not None:
                before = _state(scene, shown.group)
                del self.shown[i]
                _put(scene, shown.group, before, None)
                step._changes.append((shown.group, before, None))
            return
        mesh = _mesh_of(parts, lambda part: self._look(scene, part))
        node = self.nodes[i]
        if shown is None:
            group = Group(mesh, name=node["name"])
            mark = {"id": i}
            self._marks.append(mark)
            group.ext = {KEY: mark}
            tag_group(group, node["type"], node["name"])
            scene.groups.append(group)
            before = None
        else:
            group = shown.group
            before = _state(scene, group)
            inside = _parent_matrix(scene, group)
            if inside is not None:
                from core.group import transformed_mesh
                mesh = transformed_mesh(mesh, inside.inverted()[0])
            group.mesh, group.xform = mesh, None
        self.shown[i] = _Shown(group, _parent_matrix(scene, group))
        step._changes.append((group, before, _state(scene, group)))

    # ---- following ------------------------------------------------------------
    def pending(self, scene):
        """The work that brings the engine up to what the model shows, or
        None when nothing an element or a level is made of changed."""
        found: dict = {}
        for group, matrix in _marked(scene):
            found.setdefault(element_id(group), []).append((group, matrix))
        gone = [i for i in self.shown if i not in found]
        moved, copies, loose = [], [], []
        for i, groups in found.items():
            shown = self.shown.get(i)
            if shown is None or len({id(g) for g, _m in groups}) < len(groups):
                # Not an element here, or one shared by the copies of a
                # component: an element stands in one place.
                loose += [(g, i) for g in {id(g): g for g, _m in groups}
                          .values()]
                continue
            own = next((g for g, _m in groups if g is shown.group),
                       groups[0][0])
            for group, matrix in groups:
                if (group is shown.group
                        and _place_key(group, matrix) == shown.key):
                    continue
                way = rigid(shown.points, _points(group.mesh, matrix))
                if way is None:
                    loose.append((group, i if group is own else None))
                elif group is not own:
                    copies.append((group, matrix, i, way))
                elif group is shown.group and _still(way):
                    shown.key = _place_key(group, matrix)
                else:
                    moved.append((group, matrix, i, way))
        relevel = (self._wanted_levels(scene) != self._saved_levels
                   if self._engine is None
                   else any(self._level_changes(scene)))
        if not (gone or moved or copies or loose or relevel):
            return None

        def work(link, scene):
            link._catch_up(scene, gone, moved, copies, loose)
            return len(loose)
        return work

    def _catch_up(self, scene, gone, moved, copies, loose) -> None:
        """The engine's part of what :meth:`pending` found; the groups'
        waits for it to be accepted."""
        # Copies first: they are taken from where the engine has the
        # original, which may have moved too.
        made = [(group, matrix, self._transform(i, way, copy=True))
                for group, matrix, i, way in copies]
        for _group, _matrix, i, way in moved:
            if not _still(way):
                self._transform(i, way)
        dead = [i for i in gone + [i for _g, i in loose if i is not None]
                if i in self.nodes]
        if dead:
            self.run("element.delete", ids=dead)

        def after(step):
            def marked(group, mark):
                before = _state(scene, group)
                group.ext = {k: v for k, v in group.ext.items() if k != KEY}
                if mark is not None:
                    group.ext[KEY] = mark
                    self._marks.append(mark)
                step._changes.append((group, before, _state(scene, group)))
            for i in gone + [i for _g, i in loose]:
                self.shown.pop(i, None)
            for group, _i in loose:
                marked(group, None)
            for group, matrix, i in made:
                marked(group, {"id": i})
                self.shown[i] = _Shown(group, matrix)
            for group, matrix, i, _way in moved:
                self.shown[i] = _Shown(group, matrix)
        self._after = after

    def _transform(self, i: str, way, copy: bool = False) -> str:
        """The element turned and shifted by ``way``, or a copy of it; the
        id of the one that stands there."""
        angle, (x, y, z) = way
        for args, needed in (
                ({"op": "rotate", "center": [0.0, 0.0], "angle": angle},
                 abs(angle) > 1e-6),
                ({"op": "move", "by": [x, y], "up": z},
                 copy or max(abs(x), abs(y), abs(z)) > 1e-7)):
            if needed:
                made = self.run("element.transform", ids=[i], copy=copy,
                                **args)
                if copy:
                    i, copy = made["ids"][0], False
        return i


def _still(way) -> bool:
    return abs(way[0]) < 1e-4 and max(map(abs, way[1])) < SAME


def _rehearse(engine: Engine) -> None:
    """Two walls that meet, in a project thrown away: .NET compiles each
    routine the first time it runs, 3 s that would fall on the user's first
    walls."""
    def run(command, **args):
        return engine.call("doc.execute", command=command, args=args)
    engine.call("project.new")
    kind = run("architecture.createWallType", name="-", layers=[
        {"material": "-", "thickness": 0.02},
        {"material": "+", "thickness": 0.15, "core": True}])["id"]
    for x, y in ((0, 0), (5, 4)):
        run("architecture.addWall", typeId=kind, x1=x, y1=y, x2=5, y2=0)
    engine.take_diffs()


def _hex(color) -> str:
    return "#" + "".join(f"{round(max(0.0, min(1.0, c)) * 255):02x}"
                         for c in color[:3])


def _marked(scene):
    """``(group, world matrix)`` of every group that shows an element,
    however deep."""
    from core.group import iter_placements
    for top in scene.groups:
        for group, matrix in iter_placements(top):
            if element_id(group) is not None:
                yield group, matrix


def _parent_matrix(scene, group):
    """The world matrix of what holds ``group``; None at the root."""
    from core.group import iter_placements
    for top in scene.groups:
        for holder, matrix in iter_placements(top):
            if group in (getattr(holder, "children", None) or ()):
                return matrix
    return None


# ---- Walls -------------------------------------------------------------------

#: The wall a document starts with: name, colour and thickness (metres) of
#: each layer from one side to the other; the core is the thickest.
WALL_LAYERS = (("Paint coat", (0.96, 0.95, 0.93), 0.001),
               ("Cement plaster", (0.82, 0.80, 0.76), 0.019),
               ("Cement roughcast", (0.62, 0.61, 0.59), 0.005),
               ("Ceramic brick", (0.72, 0.42, 0.29), 0.15),
               ("Cement roughcast", (0.62, 0.61, 0.59), 0.005),
               ("Cement plaster", (0.82, 0.80, 0.76), 0.019),
               ("Paint coat", (0.96, 0.95, 0.93), 0.001))


def wall_type(link: BimLink, scene) -> str:
    """The project's wall type of :data:`WALL_LAYERS`, made when it has
    none."""
    found = next((i for i, n in link.nodes.items()
                  if n["type"] == "IfcWallType"
                  and n["name"] == tr("Wall 20 cm")), None)
    if found is not None:
        return found
    core = max(t for _n, _c, t in WALL_LAYERS)
    layers = []
    for name, color, thickness in WALL_LAYERS:
        link.material(scene, tr(name), color)
        layers.append({"material": tr(name), "thickness": thickness,
                       "core": thickness == core})
        link._read(link._engine.diffs)
    return link.run("architecture.createWallType", name=tr("Wall 20 cm"),
                    layers=layers)["id"]


def add_wall(a, b, z: float) -> BimCommand:
    """A wall from ``a`` to ``b`` (x, y) on the level at ``z``, up to the
    next one."""
    def work(link, scene):
        storey = link.storey_at(z)
        top = link.top_of(storey)
        return link.run("architecture.addWall", storeyId=storey["id"],
                        typeId=wall_type(link, scene), x1=a[0], y1=a[1],
                        x2=b[0], y2=b[1],
                        **({"top": top} if top else
                           {"top": "unconnected", "height": TOP_HEIGHT}))
    return BimCommand(work)
