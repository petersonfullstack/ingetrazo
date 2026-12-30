# SPDX-License-Identifier: GPL-3.0-or-later
"""The document's BIM side: walls, floors, roofs… kept by the BIM engine
(:mod:`core.bim_engine`) and shown here as groups, and the views, tables and
sheets it draws of them.

Each element lives once, in the engine. The model shows it as a group whose
``ext["bim"]`` names it; the group's mesh is the engine's drawing of it and
is replaced whenever the element changes. The engine's project travels in
the ``.igz`` (:data:`PROJECT`) once there is something of the user's in it.

**One undo.** A change is one :class:`BimCommand`: one step in the engine,
one in the history. What it did to the groups is kept with it, so undoing
puts back the very groups it found instead of drawing them again.

**What other tools do** to those groups is followed after each command
(:func:`follow`, like :mod:`core.terrain_platform`), in the same undo step:
a wall erased, moved, turned or copied is so in the engine, and a level
raised takes its walls with it. A wall whose shape was edited by hand is
no longer the engine's: it stays as a plain group, and the history says so.

**An engine that stops** is started again and told everything it had been
told since the document was opened (``_journal``), undone steps included.
One that cannot be started never keeps the document from being saved: the
calls it has not written go into the file with the project."""
from __future__ import annotations

import json
import math
import os
import re
import tempfile
import weakref
from collections import deque
from concurrent.futures import Future
from threading import Thread

import numpy as np
from PySide6.QtGui import QVector3D

from core.bim_engine import Engine, EngineError, EngineRefused, find_engine
from core.history import Command, CommandRejected
from core.group import new_uid
from core import steel_tables
from core.i18n import tr
from core.units import localized

#: Inside the document: the engine's project, and what the link knows of it.
PROJECT = "bim/project.ccad"
STATE = "bim/state.json"
#: The ``ext`` key of a group that shows an element.
KEY = "bim"
#: A wall goes up to the first level at least this far above its own: a
#: pavement 10 cm over the ground is no ceiling.
LEAST_STOREY = 1.8
#: The field that lifts an element of each category off its level.
LIFTS = {"wall": "base_offset", "column": "base_offset",
         "floor": "height_offset", "ceiling": "height_offset",
         "roof": "base_offset", "beam": "top_offset",
         "foundation": "top_offset", "mass": "base_offset",
         "component": "elevation", "stair": "base_offset",
         "ramp": "base_offset", "railing": "base_offset"}
#: Two shapes closer than this (metres) are the same, near the origin.
SAME = 2e-4

#: What :meth:`BimLink.run` is given to take a value away.
NOTHING = object()

#: Every document's link: an element pasted from another one is copied from
#: it. The last ones loaded are kept a while, though their scene is gone: a
#: document inserted in another is read into a scene of passage.
_links: weakref.WeakSet = weakref.WeakSet()
_loaded: deque = deque(maxlen=4)


def of(scene) -> "BimLink":
    """The document's link, made when it has none."""
    if scene.bim is None:
        scene.bim = BimLink(scene)
    return scene.bim


def attach(scene, files: dict | None) -> None:
    """The document just loaded came with these ``files`` of
    :meth:`BimLink.files` (None: without any)."""
    close(scene)
    if files:
        scene.bim = BimLink(scene)
        scene.bim.adopt(scene, files)
        _loaded.append(scene.bim)


def release(scene) -> None:
    """Every element of the model a plain group: its project is gone."""
    for group, _matrix, _free in _marked(scene.groups):
        group.ext = {k: v for k, v in group.ext.items() if k != KEY} or None


def close(scene) -> None:
    if scene.bim is not None:
        scene.bim.close()
        scene.bim = None


def element_id(group) -> str | None:
    mark = (getattr(group, "ext", None) or {}).get(KEY)
    return mark["id"] if mark else None


def follow(scene, cmd) -> tuple:
    """After ``cmd``: what it did to the groups of elements, to the levels
    or to a material's name, done in the engine too. ``(commands, notice)``:
    the commands come back applied, for the history to fold into the same
    undo step."""
    link = scene.bim
    if isinstance(cmd, BimCommand):
        return [], None
    if link is not None and link.put_away:
        from core import bim_phases
        bim_phases.hold(scene)
    if link is None or not link.has_project:
        from core.group import Group
        if not any(True for _g in _marked(
                [g for g in scene.selection if isinstance(g, Group)])):
            return [], None
        link = of(scene)                  # an element pasted in: the first
    renames = list(_renames(cmd))
    found = link.compare(scene)
    if not (renames or found or link.levels_changed(scene)):
        keep_open(scene)
        return [], None
    reason = link.asleep()
    if reason:
        raise CommandRejected(reason)
    step = BimCommand(lambda link, scene: link.catch_up(found, renames))
    step.do(scene)
    keep_open(scene)
    return [step], found.notice


def _renames(cmd):
    """``(old name, new name)`` of the materials ``cmd`` renamed."""
    from core.history import CompoundCommand, RestampMaterialCommand
    if isinstance(cmd, CompoundCommand):
        for c in cmd.commands:
            yield from _renames(c)
    elif (isinstance(cmd, RestampMaterialCommand) and cmd._new is not None
          and cmd._new.name != cmd._name):
        yield cmd._name, cmd._new.name


def steps_of(cmd):
    """The :class:`BimCommand` that go with ``cmd``, in the order they ran:
    its own followers and those of the edit session it absorbed."""
    from core.history import (CompoundCommand, ReshareDefinitionCommand,
                              ReshareInstanceCommand)
    if isinstance(cmd, (ReshareDefinitionCommand, ReshareInstanceCommand)):
        for c in cmd.inner:
            yield from steps_of(c)
    elif isinstance(cmd, CompoundCommand):
        for c in cmd.commands:
            yield from steps_of(c)
    if isinstance(cmd, BimCommand):
        yield cmd
    for c in getattr(cmd, "_followers", None) or ():
        yield from steps_of(c)


def why_not(scene, cmd) -> str | None:
    """Why ``cmd`` cannot be undone or done again now: the engine it needs
    is not to be had. Asked first, so nothing is left half undone."""
    return (of(scene).asleep() if any(s._stepped for s in steps_of(cmd))
            else None)


def keep_open(scene) -> None:
    """An element open for editing that was drawn again: the editor goes to
    its new mesh."""
    group = scene.edit_group
    if (group is not None and element_id(group) is not None
            and scene.mesh is not group.mesh):
        scene.selection.clear()
        scene.mesh = group.mesh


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
    """``(angle, center, shift)``: the turn about the vertical (degrees)
    round ``center`` (x, y) and the shift (x, y, z) after it that take
    ``before`` to ``after``; None when no such pair does."""
    if before.shape != after.shape or not len(before):
        return None
    a, b = before.mean(0).round(5), after.mean(0)
    p, q = before - a, after - b
    angle = math.atan2(float((p[:, 0] * q[:, 1] - p[:, 1] * q[:, 0]).sum()),
                       float((p[:, 0] * q[:, 0] + p[:, 1] * q[:, 1]).sum()))
    c, s = math.cos(angle), math.sin(angle)
    turn = np.array(((c, -s, 0.0), (s, c, 0.0), (0.0, 0.0, 1.0)))
    # The model keeps 32-bit coordinates, coarser the farther from the
    # origin: 0.5 mm apart at 5 km. Their noise stays out of the engine, or
    # a wall moved by 2 m would stand at 1.99999997.
    if np.abs(p @ turn.T - q).max() > max(SAME, np.abs(after).max() * 4e-7):
        return None
    return (round(math.degrees(angle), 5), (float(a[0]), float(a[1])),
            tuple(round(float(x), 5) for x in b - a))


def _mesh_of(parts, look):
    """The group's mesh out of the engine's triangles: the flat faces of one
    material whole again, with their holes, and the lines between two
    materials on one plane softened."""
    from core.mesh import Mesh
    mesh = Mesh()
    by_look: dict = {}
    for part in parts:
        attrs = look(part)
        points = part["positions"].reshape(-1, 3)
        by_look.setdefault(json.dumps(attrs, sort_keys=True, default=str), (
            attrs, []))[1].append(points[part["indices"].reshape(-1, 3)])
    for attrs, triangles in by_look.values():
        for outer, holes in _flat_faces(np.concatenate(triangles)):
            mesh.add_face(
                [QVector3D(*p) for p in outer],
                [[QVector3D(*p) for p in hole] for hole in holes] or None,
            ).attrs.update(attrs)
    for e in mesh.edges:
        if len(e.faces) == 2:
            a, b = e.faces
            one, other = a.normal(), b.normal()
            # The sides of a curved wall are one surface.
            round_ = abs(one.z()) < 1e-3 and abs(other.z()) < 1e-3
            e.soft = QVector3D.dotProduct(one, other) > (
                0.96 if round_ else 0.9999)
    return mesh


def _flat_faces(triangles):
    """``(outline, holes)`` of the flat faces the ``triangles`` ``(T, 3, 3)``
    make up, those of one plane joined."""
    import shapely
    normals = np.cross(triangles[:, 1] - triangles[:, 0],
                       triangles[:, 2] - triangles[:, 0])
    size = np.linalg.norm(normals, axis=1)
    keep = size > 1e-10
    triangles, normals = triangles[keep], normals[keep] / size[keep, None]
    # Near the element: far from the origin a plane's distance says little.
    base = triangles.reshape(-1, 3).min(0) if len(triangles) else 0.0
    near = triangles - base
    reach = (near[:, 0] * normals).sum(1)
    planes: dict = {}
    for k, key in enumerate(zip(*(normals.round(3) + 0.0).T.tolist(),
                                (reach.round(4) + 0.0).tolist())):
        planes.setdefault(key, []).append(k)
    for rows in planes.values():
        n = normals[rows[0]]
        if len(rows) == 1:
            yield triangles[rows[0]].round(6).tolist(), []
            continue
        side = np.array((1.0, 0.0, 0.0) if abs(n[0]) < 0.9
                        else (0.0, 1.0, 0.0))
        u = np.cross(side, n)
        u /= np.linalg.norm(u)
        v = np.cross(n, u)
        frame = np.stack([u, v], 1)
        flat = (near[rows] @ frame).round(6)
        whole = shapely.union_all(shapely.polygons(flat), grid_size=1e-6)
        whole = shapely.simplify(whole, 1e-6)
        foot = n * reach[rows[0]] + base

        def back(ring):
            points = np.array(ring.coords)[:-1] @ frame.T + foot
            return points.round(6).tolist()
        for poly in getattr(whole, "geoms", (whole,)):
            if poly.geom_type == "Polygon" and poly.area > 1e-10:
                poly = shapely.geometry.polygon.orient(poly)
                yield back(poly.exterior), [back(r) for r in poly.interiors]


def carry_paint(old, new, before, given, own=None, reach=1e-3,
                at=None) -> None:
    """What the user painted on ``old`` (its matrix ``before``) stays on
    ``new``, in the world: a face takes the paint of the one it stood on.
    ``given`` names the materials the engine had put there, which are no
    paint; ``own`` is the paint of the old group itself, ``reach`` how far
    the new face may stand from the old one's plane, ``at`` the matrix
    ``new`` is under."""
    from core.materials import effective_attrs
    paints = ("color", "texture", "opacity", "mat")

    def laid(mesh, matrix):
        for f in mesh.faces:
            pts = np.array([v.position.toTuple() for v in f.loop])
            if matrix is not None:
                m = np.array(matrix.data(), dtype=float).reshape(4, 4).T
                pts = pts @ m[:3, :3].T + m[:3, 3]
            n = np.cross(pts - pts[0], np.roll(pts, -1, 0) - pts[0]).sum(0)
            yield f, pts, n / (np.linalg.norm(n) or 1.0)
    painted = []
    for f, p, n in laid(old, before):
        attrs = effective_attrs(dict(f.attrs), own)
        if attrs.get("mat") not in given and any(k in attrs for k in paints):
            painted.append((attrs, p, n))
    if not painted:
        return
    for f, pts, n in laid(new, at):
        middle = pts.mean(0)
        under = [(abs((was[0] - middle) @ n), k)
                 for k, (_attrs, was, m) in enumerate(painted)
                 if n @ m > 0.9999 and abs((was[0] - middle) @ n) < reach
                 and (was.min(0) - reach <= middle).all()
                 and (middle <= was.max(0) + reach).all()]
        if under:
            attrs = painted[min(under)[1]][0]
            for k in paints:
                f.attrs.pop(k, None)
            f.attrs.update({k: attrs[k] for k in paints if k in attrs})


# ---- One change --------------------------------------------------------------

class BimCommand(Command):
    """``work(link, scene)`` — calls of :meth:`BimLink.run` — as one step of
    the engine and of the history. What ``work`` returned is ``result``."""

    def __init__(self, work, then=None, beside=None) -> None:
        self._work = work
        #: ``then(link, scene, step)`` once its groups are drawn, for what
        #: the engine does not know of them: their paint, their layer.
        self._then = then
        #: The group in whose holder and layer the new elements go.
        self._beside = beside
        self.result = None
        #: Whether the engine has a step for it: a change of nothing has none.
        self._stepped = False
        #: ``(group, before, after)`` of each group it changed.
        self._changes: list = []
        #: ``(instance, children before, after)`` of the component copies
        #: that took walls of their own.
        self._parts: list = []
        self._materials: tuple = ()
        #: The elements the model showed before and after it.
        self._shown: list = []
        #: ``(group, before, after)`` of those a phase hides or shows, and
        #: the whole of what it left out before and after.
        self._hidden: list = []
        self._away: tuple = ()
        #: The phase and the filter the model shows from it on; then, before
        #: and after it.
        self._phase: tuple | None = None
        #: Where its calls begin in the link's journal, while it is done.
        self._told = 0

    def do(self, scene) -> None:
        link = of(scene)
        if self._work is not None:
            link.change(scene, self, self._work)
            self._work = None
            return
        if self._stepped:
            link.step("redo")
        scene.materials.update(self._materials)
        for holder, _before, after in self._parts:
            holder.children = list(after)
        for group, before, after in self._changes:
            _put(scene, group, before, after)
        self._show_phase(link, 1)
        link.show_again(self._shown[1])
        scene.version += 1

    def undo(self, scene) -> None:
        link = of(scene)
        if self._stepped:
            link.step("undo")
        for group, before, after in reversed(self._changes):
            _put(scene, group, after, before)
        for holder, before, _after in self._parts:
            holder.children = list(before)
        for name, _material in self._materials:
            scene.materials.pop(name, None)
        self._show_phase(link, 0)
        link.show_again(self._shown[0])
        scene.version += 1

    def _show_phase(self, link, after: int) -> None:
        if not self._away:                # stopped before it got there
            return
        for group, *was in self._hidden:
            group.hidden = was[after]
        link.put_away, link.hidden_by_hand = self._away[after]
        if self._phase is not None:
            link.phase = self._phase[after]
            if self._phase[0][2] != self._phase[1][2]:
                link.work_in(link.phase[2])


def _state(scene, group):
    """Where ``group`` is and what it is made of; None out of the model."""
    from core.history import group_owner_list
    owner = group_owner_list(scene, group)
    if owner is None:
        return None
    return (owner, owner.index(group), group.mesh, group.xform, group.ext,
            group.ifc, group.name)


def _put(scene, group, now, then) -> None:
    """``group`` from the state ``now`` to the state ``then``."""
    if then is None:
        now[0].remove(group)
        scene.selection.discard(group)
        return
    (owner, index, group.mesh, group.xform, group.ext, group.ifc,
     group.name) = then
    if now is None:
        owner.insert(min(index, len(owner)), group)


class _Shown:
    """An element as the model shows it: its group, and what that was like
    when the engine last drew it or was told of it."""

    __slots__ = ("mark", "group", "key", "points", "size", "given", "called")

    def __init__(self, mark, group, matrix, given=(),
                 called=None) -> None:
        #: The ``{"id": …}`` its group carries.
        self.mark = mark
        self.group = group
        self.seen(matrix)
        self.points = _points(group.mesh, matrix)
        self.size = _size(group.mesh)
        #: The materials the engine gave its faces: any other is paint.
        self.given = list(given)
        #: The name it gave the group: any other is the user's.
        self.called = group.name if called is None else called

    def seen(self, matrix) -> None:
        self.key = _place_key(self.group, matrix)


def _size(mesh) -> list:
    return [len(mesh.faces), len(mesh.edges)]


def _place_key(group, matrix):
    return (id(group.mesh), group.mesh._mut_serial, *_size(group.mesh),
            None if matrix is None else tuple(matrix.data()))


class _Found:
    """What :meth:`BimLink.compare` found: ``gone`` ids; ``moved`` and
    ``copies`` as ``(group, matrix, id, way)``; ``pasted``, with its source
    (:func:`_from_source`) instead of the id; ``shared``,
    the copies that are one same group in another copy of a component, as
    ``(holder, group, matrix, id, way)``; and ``loose`` groups as ``(group,
    id)``, the id None for one the engine keeps."""

    def __init__(self) -> None:
        self.gone, self.moved, self.copies, self.pasted = [], [], [], []
        self.shared, self.loose, self.notice = [], [], None

    def __bool__(self) -> bool:
        return any((self.gone, self.moved, self.copies, self.pasted,
                    self.shared, self.loose))


class BimLink:
    def __init__(self, scene) -> None:
        #: The document it is of, while that is open.
        self.home = weakref.ref(scene)
        #: What the elements' names start with: an element is ``key:number``,
        #: the same one in every copy of the document.
        self.key = new_uid()
        #: The project the journal starts from (None: a new one), and as
        #: last read or written.
        self._opened: bytes | None = None
        #: The design option it was worked in when it was saved.
        self._opened_in: int | None = None
        self._package: bytes | None = None
        #: Whether the engine's project is newer than ``_package``.
        self._stale = False
        self._engine: Engine | None = None
        self._starting: Future | None = None
        #: ``[request, what was given]`` of every call that changed it.
        self._journal: list = []
        #: How many of them only made a new project's levels the document's.
        self._settled = 0
        #: The levels a document without any took from it (core/levels.py's
        #: data): none of the user's work.
        self.lent_levels: dict | None = None
        #: The phase, the phase filter and the design option the model shows
        #: (core/bim_phases.py), and the elements they leave out of it.
        self.phase: tuple = (None, None, None)
        self.put_away: set = set()
        #: Of those, the ones the user had hidden already.
        self.hidden_by_hand: set = set()
        #: The project as it is: ``levels``, ``types``, ``materials`` and
        #: ``elements`` (:meth:`Host.project` in rust/ingetrazo_bim).
        self.project: dict = {"levels": [], "types": [], "materials": [],
                              "elements": {}, "revision": 0, "name": ""}
        #: ``{id: _Shown}``: the elements in the model.
        self.shown: dict = {}
        #: ``{level id: the engine's}``, and the engine's type of the next
        #: element of each category. An undone one stays: it is good again
        #: when it is done again.
        self.level_ids: dict = {}
        self.next: dict = {}
        #: What the tied storeys were last made for (core/storeys.py).
        self.tied: tuple | None = None
        #: The structure last read for the analysis, and for what
        #: (core/calc_model.py).
        self.structure: tuple = (None, None)
        #: The structure of the results the document has, by its mark
        #: (core/calc_run.py).
        self.worked: tuple = (None, None)
        #: The results of a calculation still going, and their structure.
        self.working: tuple | None = None
        #: The document's levels when the engine last had them.
        self._synced: list = []
        #: What :meth:`catch_up` has to do to the groups, once the engine
        #: took its part.
        self._after = None
        #: ``{id: (export, _Shown)}`` of the elements taken away, for one cut
        #: and pasted back.
        self._cut: dict = {}
        #: The element picked in a drawing that no group shows (a room, a
        #: dimension): its number.
        self.picked: int | None = None
        #: What the last change drew again (:meth:`_join_new`).
        self._drawn: dict = {}
        #: Answers kept while the project stays: ``{question: answer}``.
        self._known: dict = {}
        self._known_at = None
        _links.add(self)

    # ---- the engine -----------------------------------------------------------
    @property
    def has_project(self) -> bool:
        """Whether there is something of the user's in the engine."""
        return bool(self._opened) or len(self._journal) > self._settled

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
            engine = None
            try:
                program = find_engine()
                if program is None:
                    raise EngineError(tr("The BIM engine is not installed"))
                engine = Engine(program)
                future.set_result(engine)
            except Exception as exc:  # noqa: BLE001 - whoever waits hears it
                if engine is not None:
                    engine.close()
                future.set_exception(
                    exc if isinstance(exc, EngineError)
                    else EngineError(f"{type(exc).__name__}: {exc}"))
        Thread(target=start, args=(self._starting,), daemon=True).start()

    def ready(self) -> None:
        """The engine up and holding the project: started, or started again
        and told every call made since the document was opened, which gives
        the elements the same numbers."""
        if self._engine is not None and self._engine.alive:
            return
        if self._engine is not None:
            self._engine.close()
            self._engine = None
        self.warm()
        starting, self._starting = self._starting, None
        engine = starting.result()
        if not self.has_project:
            self._journal.clear()
            self._settled = 0
        try:
            self._load(engine)
        except BaseException:
            engine.close()
            raise
        self._engine = engine
        if not self.has_project:
            self._settle()

    def asleep(self) -> str | None:
        """Why the engine cannot be had, for the user; None once it is
        up."""
        try:
            self.ready()
        except EngineError as exc:
            return tr("BIM engine: {reason}", reason=exc)
        return None

    def _settle(self) -> None:
        """A project just made has the document's levels; a document without
        any takes those it came with."""
        from core import levels
        scene = self.home()
        if scene is None:
            return
        if not levels.items_of(scene):
            scene.plugin_data = {**(scene.plugin_data or {}),
                                 levels.KEY: levels.payload([
                                     {"name": lv["name"], "z": lv["z"]}
                                     for lv in self.levels()])}
            self.lent_levels = scene.plugin_data[levels.KEY]
        self.level_ids = {}
        self._tell("begin")
        self._sync_levels(scene)
        self._tell("commit", name="IngeTrazo")
        self.project = self._engine.ask("project")
        self._synced = _wanted_levels(scene)
        self._settled = len(self._journal)

    def _load(self, engine: Engine) -> None:
        try:
            if self._opened is None:
                engine.ask("new")
            else:
                _with_file(self._opened, lambda path: engine.ask(
                    "open", path=path))
                if self._opened_in is not None and self._opened_in in {
                        o["id"] for s in engine.ask(
                            "run", command="options_list", args={})["sets"]
                        for o in s["options"]}:
                    engine.ask("run", command="option_active_set",
                               args={"option": self._opened_in})
            for request, given in self._journal:
                _again(engine, request, given)
        except EngineRefused as exc:
            raise EngineError(str(exc)) from exc
        engine.ask("changes")             # what the model shows already
        project = engine.ask("project")
        if any(str(number(i)) not in project["elements"]
               for i in self.shown):
            raise EngineError(tr("The project could not be opened again"))
        self.project = project

    def _tell(self, request: str, **given):
        """A request that changes the project."""
        answer = self._engine.ask(request, **given)
        path = (given.get("args") or {}).get("path")
        if isinstance(path, str):         # a railing has a path, too
            # A file may be gone by the time it is needed again.
            given = {**given, "files": _files_of(path)}
        self._journal.append([request, given])
        return answer

    def run(self, command: str, **args):
        """One of the engine's commands, inside a :class:`BimCommand`; what
        is None is not said, and :data:`NOTHING` says none."""
        return self._tell("run", command=command, args={
            k: None if v is NOTHING else v for k, v in args.items()
            if v is not None})

    def query(self, command: str, **args):
        """One of the engine's queries; its answer is kept while the project
        stays."""
        self.ready()
        if self._known_at != self.project["revision"]:
            self._known, self._known_at = {}, self.project["revision"]
        key = command + json.dumps(args, sort_keys=True)
        if key not in self._known:
            self._known[key] = self._engine.ask(
                "run", command=command, args=args)
        return self._known[key]

    def write(self, command: str, **args):
        """One of the engine's commands that read or write a file and leave
        the project as it is."""
        self.ready()
        return self._engine.ask("run", command=command, args=args)

    def ask(self, what: str, **given):
        """The drawing, the table or the sheet of a view."""
        self.ready()
        return self._engine.ask(what, **given)

    def word(self, key: str) -> str:
        """One of the engine's own texts, in the user's language."""
        self.ready()
        return self._engine.words.get(key, key)

    # ---- its elements ----------------------------------------------------------
    def id_of(self, n: int) -> str:
        """The name here of the engine's element ``n``."""
        return f"{self.key}:{n}"

    def row(self, i: str) -> dict:
        """What the project says of the element ``i``: ``category``,
        ``type``, ``level``, ``mark``."""
        return self.project["elements"][str(number(i))]

    def params(self, i: str) -> dict:
        """Everything the engine knows of the element ``i``."""
        return self.query("element_get", id=number(i))

    def types(self, category: str) -> list[dict]:
        """``{"id", "name", "sort"}`` of the types of ``category`` — or of
        ``category:sort``, those whose sort starts so — by name."""
        category, _colon, sort = category.partition(":")
        return sorted((t for t in self.project["types"]
                       if t["category"] == category
                       and (t["sort"] or "").startswith(sort)),
                      key=lambda t: t["name"].casefold())

    def warmed(self) -> bool:
        """Whether :meth:`asleep` answers at once: the engine :meth:`warm`
        sent for came up, or could not."""
        return self.awake or (self._starting is not None
                              and self._starting.done())

    @property
    def awake(self) -> bool:
        """Whether the engine answers at once, without being started."""
        return self._engine is not None and self._engine.alive

    def step(self, request: str) -> None:
        """The engine's undo or redo of one step."""
        self.ready()
        self._tell(request)
        self._engine.ask("changes")       # the history draws it itself
        self.project = self._engine.ask("project")
        self._stale = True

    def work_in(self, option: int | None) -> None:
        """The engine working in a design option (None: the main model); the
        history puts the groups back itself."""
        self.ready()
        self._tell("run", command="option_active_set",
                   args={"option": option})
        self._engine.ask("changes")

    # ---- the document ---------------------------------------------------------
    def files(self, scene) -> dict:
        """What the document being written keeps: the engine's project as it
        is now and the link's own state. With the engine gone, the project
        as it was opened and the calls since: nothing keeps a document from
        being saved, and nothing is lost."""
        if not self.has_project:
            return {}
        found = self.compare(scene)
        late = [*found.gone, *(x[2] for x in found.moved),
                *(i for _g, i in found.loose if i in self.shown)]
        state = {"key": self.key, "levels": self.level_ids,
                 "next": self.next,
                 "synced": self._synced,
                 "phase": self.phase, "away": sorted(self.put_away),
                 "by_hand": sorted(self.hidden_by_hand),
                 "opened_in": self.phase[2],
                 "given": {i: s.given for i, s in self.shown.items()},
                 "called": {i: s.called for i, s in self.shown.items()},
                 # Elements the engine has not followed yet.
                 "late": {i: [self.shown[i].points.tolist(),
                              self.shown[i].size] for i in late}}
        project = self._package
        if self._stale:
            try:
                self.ready()
                project = self._package = _with_file(
                    None, lambda path: self._engine.ask("save", path=path))
                self._stale = False
            except EngineError:
                project = self._opened
                state["calls"] = self._journal
                state["opened_in"] = self._opened_in
        out = {STATE: json.dumps(state).encode("utf-8")}
        if project is not None:
            out[PROJECT] = project
        return out

    def adopt(self, scene, files: dict) -> None:
        """Take a loaded document's ``files`` and the groups that show its
        elements."""
        state = json.loads(files[STATE])
        self._opened = self._package = files.get(PROJECT)
        self.key = state["key"]
        self.level_ids = state["levels"]
        self.next = state["next"]
        self._synced = [tuple(lv) for lv in state["synced"]]
        self.phase = tuple(state.get("phase", (None, None, None)))
        self.put_away = set(state.get("away", ()))
        self.hidden_by_hand = set(state.get("by_hand", ()))
        self._opened_in = state.get("opened_in", self.phase[2])
        self._journal = state.get("calls", [])
        self._stale = bool(self._journal)
        late = state["late"]
        for group, matrix, _holder in _marked(scene.groups):
            mark = group.ext[KEY]
            if mark["id"] not in self.shown:
                self.shown[mark["id"]] = _Shown(
                    mark, group, matrix, state["given"].get(mark["id"], ()))
                self.shown[mark["id"]].called = state["called"].get(
                    mark["id"])
        for i, (points, size) in late.items():
            shown = self.shown.get(i)
            if shown is None:                 # erased, and it was not told
                from core.group import Group
                shown = self.shown[i] = _Shown({"id": i}, Group(), None)
            shown.key = None
            shown.points = np.array(points, dtype=float).reshape(-1, 3)
            shown.size = size

    # ---- a change -------------------------------------------------------------
    def change(self, scene, step: BimCommand, work) -> None:
        """Run ``work`` as one step of the engine and show what it did."""
        known = set(scene.materials)
        shown = list(self.shown.values())
        try:
            self.ready()
            told = step._told = len(self._journal)
            try:
                self._tell("begin")
                self._sync_levels(scene)
                self._sync_materials(scene)
                step.result = work(self, scene)
                self._join_new()
                step._stepped = self._tell("commit", name="IngeTrazo")
            except BaseException:
                # As if it had not been: an engine started again must not
                # be told half a change.
                del self._journal[told:]
                self._after = None
                for name in set(scene.materials) - known:
                    del scene.materials[name]
                if self._engine.alive:
                    self._engine.ask("rollback")
                    self._engine.ask("changes")   # as the model shows them
                    self.project = self._engine.ask("project")
                raise
        except EngineRefused as exc:
            raise CommandRejected(why(str(exc))) from exc
        except EngineError as exc:
            raise CommandRejected(tr("BIM engine: {reason}",
                                     reason=exc)) from exc
        if not step._stepped:
            # The design option worked on is of no step, and the elements
            # made from now on go into it.
            self._journal[told:] = [
                call for call in self._journal[told:]
                if call[1].get("command") == "option_active_set"]
        drawn = self._drawn
        self.project = self._engine.ask("project")
        rows = self.project["elements"]
        # One of a design option that is not shown is not drawn: its group
        # stays, put away, with all the user gave it.
        kept = {n for n in drawn["gone"] if self._in_option(rows, str(n))}
        self._stale = True
        step._shown = [shown, shown]
        after, self._after = self._after, None
        try:
            if after is not None:
                after(scene, step)
            for n in drawn["gone"]:
                if n not in kept:
                    self._show(scene, step, self.id_of(n), ())
            for n, parts in drawn["changed"].items():
                self._show(scene, step, self.id_of(n), parts)
            self._call_again(scene, step)
            from core import bim_blocks, bim_phases
            was = self.phase
            self.phase = bim_phases.there(self, step._phase or was)
            step._phase = (was, self.phase) if self.phase != was else None
            bim_phases.follow(self, scene, step)
            bim_blocks.follow(self, scene, step, {
                self.id_of(int(n)) for n in (*drawn["changed"], *kept)})
            if step._then is not None:
                step._then(self, scene, step)
        except BaseException:
            # The engine has it and the model does not: neither will.
            step._materials = tuple((n, None) for n in
                                    set(scene.materials) - known)
            step.undo(scene)
            raise
        self._synced = _wanted_levels(scene)
        step._shown = [shown, list(self.shown.values())]
        step._materials = tuple((n, m) for n, m in scene.materials.items()
                                if n not in known)
        scene.version += 1

    @staticmethod
    def _in_option(rows: dict, n: str) -> bool:
        """Whether the element is of a design option, by itself or with what
        it is in."""
        row = rows.get(n)
        return row is not None and (row["option"] is not None or bool(
            row["host"] and (rows.get(str(row["host"])) or {}).get(
                "option") is not None))

    def _join_new(self) -> None:
        """What the step made or moved, joined with what it goes through: a
        column or a beam takes its place out of the walls. ``_drawn`` is then
        all that changed."""
        drawn = self._engine.ask("changes")
        rows = self._engine.ask("project")["elements"]
        cutters = {n for n in drawn["changed"] if n in rows
                   and rows[n]["category"] in ("column", "beam")}
        walls = {n for n in drawn["changed"] if n in rows
                 and rows[n]["category"] == "wall"}
        there: dict = {}

        def points(n):
            if n not in there:
                parts = drawn["changed"].get(n)
                shown = self.shown.get(self.id_of(int(n)))
                there[n] = (np.concatenate([p["positions"].reshape(-1, 3)
                                            for p in parts]) if parts
                            else shown.points if shown is not None
                            else np.empty((0, 3)))
            return there[n]

        def of(category, new):
            return new | {n for n, row in rows.items()
                          if row["category"] == category}
        pairs = {(c, w) for c in cutters for w in of("wall", walls)}
        pairs |= {(c, w) for w in walls
                  for c in of("column", of("beam", cutters))}
        joined = False
        for c, w in sorted(pairs):
            if _go_through(points(c), points(w)):
                try:
                    self.run("geometry_join", first=int(c), second=int(w))
                    joined = True
                except EngineRefused:     # they only touch
                    pass
        if joined:
            again = self._engine.ask("changes")
            drawn = {"changed": {**drawn["changed"], **again["changed"]},
                     "gone": [*drawn["gone"], *again["gone"]]}
        self._drawn = drawn

    # ---- levels ---------------------------------------------------------------
    def levels(self) -> list[dict]:
        """The engine's levels, the lowest first: ``id``, ``name``, ``z``."""
        return sorted(self.project["levels"], key=lambda lv: lv["z"])

    def level_at(self, scene, z: float) -> dict:
        """The engine's level that something at ``z`` stands on."""
        from core import levels
        z = levels.under(scene, z)
        return min(self.levels(), key=lambda lv: (
            abs(lv["z"] - z) > SAME, lv["id"] not in self.level_ids.values(),
            abs(lv["z"] - z)))

    def top_of(self, level) -> int | None:
        """The level a wall on ``level`` goes up to."""
        ours = set(self.level_ids.values())
        return next((lv["id"] for lv in self.levels() if lv["id"] in ours
                     and lv["z"] >= level["z"] + LEAST_STOREY), None)

    def settle_levels(self, scene) -> None:
        """While there is nothing of the user's in the engine its levels
        follow the document's out of the history."""
        if self.awake and not self.has_project and self.levels_changed(scene):
            self._settle()

    def levels_changed(self, scene) -> bool:
        wanted = _wanted_levels(scene)
        return bool(wanted) and wanted != self._synced

    def _sync_levels(self, scene) -> None:
        """The engine's levels made the document's, each by its id."""
        wanted = _wanted_levels(scene)
        if not wanted:
            return
        have = {lv["id"]: lv for lv in self.levels()}
        taken = {n for n in self.level_ids.values() if n in have}
        spare = [n for n in have if n not in taken and not any(
            row["level"] == n for row in self.project["elements"].values())]
        for level, _name, z, _plan in wanted:
            if self.level_ids.get(level) in have or not spare:
                continue
            # One the engine came with: at that height, else any.
            own = min(spare, key=lambda n: abs(have[n]["z"] - z))
            spare.remove(own)
            self.level_ids[level] = own
        for n in spare:
            if len(have) > 1:
                self.run("level_delete", level=n)
                del have[n]
        changes = [(z - have[n]["z"], z, name, n) for level, name, z, _plan in wanted
                   if (n := self.level_ids.get(level)) in have]
        # Those that rise from the top one down, those that sink from the
        # lowest up: no level passes through another.
        for rise, z, name, n in sorted(
                changes, key=lambda c: -c[1] if c[0] > 0 else c[1]):
            new = {}
            if name != have[n]["name"]:
                new["name"] = name
            if abs(rise) > 1e-6:
                new["elevation"] = z
            if new:
                self.run("level_set", level=n, **new)
                if "name" in new:
                    self._name_plans(have[n]["name"], name)
        for level, name, z, _plan in wanted:
            if self.level_ids.get(level) not in have:
                self.level_ids[level] = self.run(
                    "level_create", name=name, elevation=z)["id"]
        if wanted != self._synced:
            self._sync_plans(wanted)

    def _sync_plans(self, wanted) -> None:
        """A level that became a reference loses its plans, and one that is
        no longer gets them; those the user took off stay so."""
        had = {lv[0]: lv[3] for lv in self._synced}
        plans: dict = {}
        for view in self._engine.ask("run", command="views_list"):
            if view["category"] in ("floor_plan", "ceiling_plan"):
                level = self._engine.ask("run", command="view_get", args={
                    "view": view["id"]})["params"]["level"]
                plans.setdefault(level, []).append(view["id"])
        for level, name, _z, plan in wanted:
            n = self.level_ids[level]
            if not plan:
                for view in plans.get(n, ()):
                    self.run("view_delete", view=view)
            elif had.get(level) is False and n not in plans:
                for kind in ("floor_plan", "ceiling_plan"):
                    self.run("view_create", kind=kind, level=n, name=name)

    def _name_plans(self, old: str, new: str) -> None:
        """The plans called as their level go on being so."""
        for view in self._engine.ask("run", command="views_list"):
            if view["name"] == old:
                self.run("view_set", view=view["id"], name=new)

    # ---- materials ------------------------------------------------------------
    def _sync_materials(self, scene) -> None:
        """A material of the document with the engine's name gives it its
        colour."""
        for row in self.project["materials"]:
            mine = scene.materials.get(row["name"])
            if mine is not None and mine.color is not None:
                color = _bytes(mine.color)
                if row["color"] != color:
                    self._paint(row["name"], color)

    def _paint(self, name: str, color: list) -> None:
        self.run("material_set", material=name, values={"color": color})

    def material(self, scene, name: str, color) -> str:
        """The engine's material ``name``, made when it has none; the
        document gets it too, with ``color`` when it is new to it."""
        from core.materials import Material
        mine = scene.materials.get(name)
        if mine is None:
            mine = scene.materials[name] = Material(name, tuple(color))
        if not any(m["name"] == name for m in self.project["materials"]):
            color = _bytes(mine.color or color)
            self.run("material_create", name=name, color=color)
            self.project["materials"].append({"name": name, "color": color})
        return name

    # ---- showing --------------------------------------------------------------
    def show_again(self, shown: list) -> None:
        self.shown = {s.mark["id"]: s for s in shown}

    def _look(self, scene, part) -> dict:
        """The paint of one of the engine's parts: the document's material
        of that name, or the engine's colour."""
        name = part["material"]
        mine = scene.materials.get(name)
        if mine is not None:
            return mine.face_attrs()
        out = {"color": tuple(c / 255 for c in part["color"])}
        if name:
            out["mat"] = name
        if part["transparency"] > 0:
            out["opacity"] = 1.0 - part["transparency"]
        return out

    def _show(self, scene, step: BimCommand, i: str, drawing) -> None:
        from core.bim import tag_group
        from core.group import Group
        shown = self.shown.get(i)
        parts = [p for p in drawing if len(p["indices"])]
        if not parts:
            if shown is not None:
                before = _state(scene, shown.group)
                del self.shown[i]
                _put(scene, shown.group, before, None)
                step._changes.append((shown.group, before, None))
            return
        looks = {id(part): self._look(scene, part) for part in parts}
        mesh = _mesh_of(parts, lambda part: looks[id(part)])
        row = self.row(i)
        name = self.called(i)
        if shown is None:
            mark = {"id": i}
            group = Group(mesh, name=name)
            group.ext = {KEY: mark}
            tag_group(group, CLASSES.get(row["category"],
                                         "IfcBuildingElementProxy"), name)
            home = scene.groups
            if step._beside is not None:
                from core.history import group_owner_list
                home = group_owner_list(scene, step._beside)
                group.layer = step._beside.layer
            home.append(group)
            before = None
        else:
            mark, group = shown.mark, shown.group
            before = _state(scene, group)
            inside = _parent_matrix(scene, group)
            old = (group.xform if inside is None else
                   inside if group.xform is None else inside * group.xform)
            carry_paint(group.mesh, mesh, old, shown.given)
            group.xform = None
        inside = _parent_matrix(scene, group)
        if inside is not None:
            from core.group import transformed_mesh
            mesh = transformed_mesh(mesh, inside.inverted()[0])
        group.mesh = mesh
        self.shown[i] = _Shown(mark, group, _parent_matrix(scene, group),
                               sorted({a["mat"] for a in looks.values()
                                       if "mat" in a}),
                               shown.called if shown is not None else None)
        step._changes.append((group, before, _state(scene, group)))

    def called(self, i: str) -> str:
        """The name of an element's group: its number, or what it is."""
        row = self.row(i)
        return row["mark"] or self.name_of(row["category"])

    def name_of(self, category: str) -> str:
        """What one element of ``category`` is called."""
        words = self._engine.words
        return (words.get("tool-" + _TOOLS.get(category, category))
                or words.get("category-" + category) or category)

    def names_of(self, category: str) -> str:
        """What the elements of ``category`` are called together."""
        return self.word("category-" + _TOOLS.get(category, category))

    def _call_again(self, scene, step: BimCommand) -> None:
        """An element is called by its mark, which changes without its being
        drawn again."""
        for i, shown in self.shown.items():
            group = shown.group
            name = self.called(i)
            if shown.called != name and group.name == shown.called:
                before = _state(scene, group)
                if before is not None:
                    group.name = shown.called = name
                    group.ifc = {**(group.ifc or {}), "name": name}
                    step._changes.append((group, before,
                                          _state(scene, group)))

    # ---- following ------------------------------------------------------------
    def compare(self, scene) -> _Found:
        """What the model did to the elements that the engine does not know
        yet."""
        out, found = _Found(), {}
        for group, matrix, holder in _marked(scene.groups):
            found.setdefault(element_id(group), []).append(
                (group, matrix, holder))
        out.gone = [i for i in self.shown if i not in found]
        for i, groups in found.items():
            shown = self.shown.get(i)
            if shown is not None and not any(
                    g is shown.group or _way(shown, g, m)
                    for g, m, _h in groups) and any(
                    _from_source(i, *x[:2], self) for x in groups):
                # Two documents that were one have the same ids: it is the
                # other's.
                out.gone.append(i)
                shown = None
            if shown is None:
                but = self if i in self.shown else None
                for group, matrix, _holder in groups:
                    origin = _from_source(i, group, matrix, but)
                    if origin:
                        out.pasted.append((group, matrix, *origin))
                    else:
                        out.loose.append((group, None))
                        out.notice = tr("An object of another project: it "
                                        "is a plain group here")
                continue
            own = next((g for g, _m, _h in groups if g is shown.group),
                       groups[0][0])
            seen: set = set()
            for group, matrix, holder in groups:
                again = id(group) in seen
                # In two places of one holder, or under a holder that is
                # itself in two: nothing to tell them apart by.
                twice = (id(group), id(holder)) in seen
                seen |= {id(group), (id(group), id(holder))}
                if (group is shown.group and not again
                        and _place_key(group, matrix) == shown.key):
                    continue
                way = _way(shown, group, matrix)
                if again and way and not twice:
                    out.shared.append((holder, group, matrix, i, way))
                elif way is None or again:
                    out.loose.append((group, i if group is own else None))
                    out.notice = tr("Edited as a plain group: it is out of "
                                    "the BIM tables now")
                elif group is not own:
                    out.copies.append((group, matrix, i, way))
                elif group is shown.group and _still(way):
                    shown.seen(matrix)
                else:
                    out.moved.append((group, matrix, i, way))
        return out

    def catch_up(self, found: _Found, renames) -> None:
        """The engine's part of what :meth:`compare` found; the groups'
        waits for it to be accepted."""
        for old, new in renames:
            if any(m["name"] == old for m in self.project["materials"]):
                self.run("material_rename", material=old, name=new)
        # Copies first: they are taken from where the engine has the
        # original, which may have moved too.
        made = [(group, matrix, self._transform(i, way, copy=True), i)
                for group, matrix, i, way in found.copies]
        made += [(group, matrix, self._paste(source, way), None)
                 for group, matrix, source, way in found.pasted]
        parts = [(holder, group, matrix, self._transform(i, way, copy=True),
                  i) for holder, group, matrix, i, way in found.shared]
        for _group, _matrix, i, way in found.moved:
            if not _still(way):
                self._transform(i, way)
        there = [i for i in found.gone
                 if str(number(i)) in self.project["elements"]]
        for i in there:
            self._cut[i] = (self._clip(i), self.shown[i])
        dead = dict.fromkeys(found.gone + [i for _g, i in found.loose
                                           if i is not None])
        last = [number(i) for i in dead
                if str(number(i)) in self.project["elements"]]
        if last:
            self.run("elements_delete", ids=last)

        def after(scene, step):
            def marked(group, mark):
                before = _state(scene, group)
                group.ext = {k: v for k, v in group.ext.items() if k != KEY}
                if mark is not None:
                    group.ext[KEY] = mark
                group.ext = group.ext or None
                step._changes.append((group, before, _state(scene, group)))

            def given(i):
                """What the engine put on it, and what it called it."""
                known = self.shown.get(i)
                return (known.given, known.called) if known else ((), None)
            for holder, group, matrix, i, was in parts:
                # This copy of the component gets a wall of its own; the
                # rest of it stays shared.
                from core.group import copy_group
                mine = copy_group(group)
                mark = {"id": i}
                mine.ext = {**(mine.ext or {}), KEY: mark}
                before = list(holder.children)
                holder.children = [mine if c is group else c for c in before]
                step._parts.append((holder, before, list(holder.children)))
                self.shown[i] = _Shown(mark, mine, matrix, *given(was))
            for group, matrix, i, was in made:
                mark = {"id": i}
                marked(group, mark)
                self.shown[i] = _Shown(mark, group, matrix, *given(was))
            for group, matrix, i, _way in found.moved:
                self.shown[i] = _Shown(group.ext[KEY], group, matrix,
                                       *given(i))
            for group, _i in found.loose:
                marked(group, None)
            for i in dead:
                del self.shown[i]
        self._after = after

    def _paste(self, source, way) -> str:
        """An element of another document, or one cut from this one
        (:func:`_from_source`), made here and taken where its group stands."""
        clip, _shown = source
        element, kind = clip() if callable(clip) else clip
        n = self._own_type(element, kind)
        element = {**element, "type_id": n, "level": min(
            self.levels(), key=lambda lv: abs(lv["z"] - kind["z"]))["id"]}
        shift = kind["z"] - next(lv["z"] for lv in self.levels()
                                 if lv["id"] == element["level"])
        made = self.run("elements_paste",
                        elements=[element])["created"]
        if not made:
            raise EngineRefused(tr("this element cannot be brought here"))
        angle, center, (x, y, z) = way
        return self._transform(self.id_of(made[0]), (
            angle, center, (x, y, round(z + shift, 5))))

    def _own_type(self, element: dict, kind: dict) -> int:
        """The type here like that of an element of another project: the one
        with its name, else a copy of it."""
        mine = self.types(kind["category"])
        same = next((t for t in mine if t["name"] == kind["name"]), None)
        if same is None:
            made = self.run("type_duplicate", type=mine[0]["id"],
                            name=kind["name"])["id"]
            self.run("type_set", type=made, params=kind["params"])
            return made
        return same["id"]

    def _clip(self, i: str) -> tuple:
        """The element as another project can take it in, and its type."""
        n, row = number(i), self.row(i)
        element, = self._engine.ask("run", command="elements_export", args={
            "ids": [n]})["elements"][:1]
        kind = self._engine.ask("run", command="type_get",
                                args={"type": row["type"]})
        z = next(lv["z"] for lv in self.levels() if lv["id"] == row["level"])
        return element, {"name": kind["name"], "category": row["category"],
                         "params": kind["params"], "z": z}

    def _lend(self, i: str) -> tuple:
        """:meth:`_clip`, for another document."""
        self.ready()
        out = self._clip(i)
        home = self.home()
        if home is None or home.bim is not self:
            self.close()                  # woken for this alone
        return out

    def _transform(self, i: str, way, copy: bool = False) -> str:
        """The element turned and shifted by ``way``, or a copy of it; the
        id of the one that stands there."""
        angle, center, (x, y, z) = way
        n = number(i)
        if copy:
            n = self.run("elements_copy", ids=[n], delta=[x, y])["created"][0]
            if abs(angle) > 1e-5:
                self.run("elements_rotate", ids=[n], angle=angle,
                         center=[center[0] + x, center[1] + y])
        else:
            if abs(angle) > 1e-5:
                self.run("elements_rotate", ids=[n], angle=angle,
                         center=list(center))
            if x or y:
                self.run("elements_move", ids=[n], delta=[x, y])
        if abs(z) > SAME:
            self._lift(n, z)
        return self.id_of(n)

    def _lift(self, n: int, z: float) -> None:
        known = self._engine.ask("run", command="element_get",
                                 args={"id": n})
        field = LIFTS.get(known["category"])
        if field is None or field not in known["params"]:
            raise EngineRefused(tr("this element does not leave its level"))
        self.run("element_set", id=n, params={
            field: round(float(known["params"][field] or 0.0) + z, 5)})


def _go_through(one: np.ndarray, other: np.ndarray) -> bool:
    """Whether two bodies fill some of the same place, as their outlines in
    plan and their heights say."""
    if not len(one) or not len(other):
        return False
    low = np.maximum(one.min(0), other.min(0))
    if (np.minimum(one.max(0), other.max(0)) - low < 1e-3).any():
        return False
    import shapely
    a, b = (shapely.MultiPoint(p[:, :2]).convex_hull for p in (one, other))
    return a.intersection(b).area > 1e-5


def _files_of(path: str) -> dict:
    """The file a command reads, and those a glTF names beside it, as
    ``{name: base64}``, to be read again when they are gone."""
    from base64 import b64encode
    from pathlib import Path
    from urllib.parse import unquote
    main = Path(path)
    names = [main.name]
    if main.suffix.lower() == ".gltf":
        known = json.loads(main.read_text(encoding="utf-8"))
        names += [unquote(x["uri"]) for key in ("buffers", "images")
                  for x in known.get(key, ()) if not x.get(
                      "uri", "data:").startswith("data:")]
    return {n: b64encode((main.parent / n).read_bytes()).decode("ascii")
            for n in names if (main.parent / n).is_file()}


def _again(engine: Engine, request: str, given: dict) -> None:
    """One call of the journal told to an engine just started."""
    given = dict(given)
    files = given.pop("files", None)
    if not files:
        engine.ask(request, **given)
        return
    from base64 import b64decode
    from pathlib import Path
    with tempfile.TemporaryDirectory(prefix="ingetrazo-") as folder:
        root = Path(folder).resolve()
        for name, data in files.items():
            place = (root / name).resolve()
            if root in place.parents:
                place.parent.mkdir(parents=True, exist_ok=True)
                place.write_bytes(b64decode(data))
        args = given["args"]
        engine.ask(request, **{**given, "args": {
            **args, "path": str(root / Path(args["path"]).name)}})


def number(i: str) -> int:
    """The engine's number of the element ``i``."""
    return int(i.rpartition(":")[2])


#: The engine's word for a category, where it is not the category itself.
_TOOLS = {"wallopening": "wall-opening", "foundation": "footing",
          "roomseparator": "room-separator", "cabletray": "cable-tray",
          "lightningconductor": "lightning-conductor",
          "propertyline": "property-line"}
#: IFC class of each of the engine's categories.
CLASSES = {
    "wall": "IfcWall", "floor": "IfcSlab", "ceiling": "IfcCovering",
    "roof": "IfcRoof", "column": "IfcColumn", "beam": "IfcBeam",
    "door": "IfcDoor", "window": "IfcWindow", "stair": "IfcStair",
    "ramp": "IfcRamp", "railing": "IfcRailing", "foundation": "IfcFooting",
    "pile": "IfcPile", "pipe": "IfcPipeSegment",
    "conduit": "IfcCableCarrierSegment", "truss": "IfcElementAssembly",
    "cabletray": "IfcCableCarrierSegment", "room": "IfcSpace",
    "component": "IfcFurnishingElement", "valve": "IfcValve",
    "lightningconductor": "IfcCableSegment", "connection": "IfcPlate"}


def _with_file(data: bytes | None, use) -> bytes:
    """``use(path)`` with ``data`` in a file, or what it wrote there: the
    engine reads and writes its projects by name."""
    handle, path = tempfile.mkstemp(".ccad", "ingetrazo-")
    os.close(handle)
    try:
        if data is not None:
            with open(path, "wb") as f:
                f.write(data)
        use(path)
        with open(path, "rb") as f:
            return f.read()
    finally:
        os.unlink(path)


def why(reason: str) -> str:
    """The engine's refusal, for the user: some are in English alone. Its
    limits are in metres, and shown in millimetres."""
    name, *ends = limit.groups() if (limit := _LIMIT.match(reason)) else [""]
    key = name.removeprefix("the ").replace("guardrail ", "")
    word = _LIMITED.get(key) or steel_tables.WORDS.get(key)
    if word is None:
        return tr("BIM engine: {reason}", reason=tr(reason))
    count = key in _COUNTED
    low, high = (localized(f"{float(v) * (1 if count else 1000):g}")
                 for v in ends)
    unit = "" if count else " mm"
    if key in ("deck_weight", "grating"):
        unit = " kg/m²"
    text = tr("{name}: from {low} to {high}", name=tr(word), low=low + unit,
              high=high + unit)
    return text if "or 0" not in reason else text + " " + tr("(or 0)")


_LIMIT = re.compile(r"([a-z][a-z_ ]*?) must be between ([\d.]+) and ([\d.]+)")
#: The sizes a steel piece is made with, beside those of its joints.
_LIMITED = {"height": "Height", "bays": "Bays", "tiers": "Heights of the "
            "beams", "joist_spacing": "Joist spacing", "deck_thickness":
            "Deck thickness", "deck_weight": "Deck weight", "grating":
            "Deck weight", "mid_rail": "Middle rail", "toe_board":
            "Toe board", "tube": "Tube diameter", "wall": "Tube wall"}
_COUNTED = {"rows", "columns", "flange_rows", "bays", "deck_weight",
            "grating"}


def _from_source(i: str, group, matrix, but=None):
    """``((its clip as a call, its _Shown), way)`` of the element ``i`` that
    ``group`` is a copy of, in any document but the link ``but``; None when
    nobody knows it, or not in that shape."""
    for link in list(_links):
        if link is but:
            continue
        known = []
        if i in link.shown:
            known.append((lambda link=link: link._lend(i), link.shown[i]))
        if i in link._cut:
            text, shown = link._cut[i]
            known.append((lambda text=text: text, shown))
        for source in known:
            way = _way(source[1], group, matrix)
            if way:
                return source, way
    return None


def _way(shown: _Shown, group, matrix):
    """How ``group`` stands from where ``shown`` stood (:func:`rigid`); None
    when it is no longer the same shape."""
    return (rigid(shown.points, _points(group.mesh, matrix))
            if _size(group.mesh) == shown.size else None)


def _still(way) -> bool:
    return abs(way[0]) < 1e-4 and max(map(abs, way[2])) < SAME


def _wanted_levels(scene) -> list:
    """The document's levels, the lowest first: ``(id, name, height, whether
    it has its plans)``."""
    from core import levels
    return [(lv["id"], lv["name"], round(lv["z"], 6), lv["plan"])
            for lv in reversed(levels.levels_of(scene))]


def _bytes(color) -> list:
    return [round(max(0.0, min(1.0, c)) * 255) for c in color[:3]]


def _marked(groups, base=None, holder=None):
    """``(group, world matrix, holder)`` of every group among ``groups``
    that shows an element, however deep; ``holder`` is what it is directly
    in, None at the top."""
    for group in groups:
        matrix = group.xform
        if base is not None:
            matrix = base if matrix is None else base * matrix
        if element_id(group) is not None:
            yield group, matrix, holder
        if group.children:
            yield from _marked(group.children, matrix, group)


def matrix_of(scene, group):
    """The world matrix of an element's group."""
    return next(m for g, m, _h in _marked(scene.groups) if g is group)


def _parent_matrix(scene, group):
    """The world matrix of what holds ``group``; None at the root."""
    from core.group import iter_placements
    for top in scene.groups:
        for holder, matrix in iter_placements(top):
            if group in (getattr(holder, "children", None) or ()):
                return matrix
    return None
