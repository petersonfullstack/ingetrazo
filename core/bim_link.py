# SPDX-License-Identifier: GPL-3.0-or-later
"""The document's BIM side: walls, slabs… kept by the BIM engine
(:mod:`core.bim_engine`) and shown here as groups.

Each element lives once, in the engine. The model shows it as a group whose
``ext["bim"]`` names it; the group's mesh is the engine's drawing of it and
is replaced whenever the element changes. The engine's project travels in
the ``.igz`` (:data:`PROJECT`), and the engine itself is started by the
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
told since the document was opened (``_journal``), undone steps included.
One that cannot be started never keeps the document from being saved: the
calls it has not written go into the file with the project."""
from __future__ import annotations

import base64
import json
import math
import weakref
from collections import deque
from concurrent.futures import Future
from threading import Thread

import numpy as np
from PySide6.QtGui import QVector3D

from core.bim_engine import Engine, EngineError, EngineRefused, find_engine
from core.history import Command, CommandRejected
from core.i18n import tr

#: Inside the document: the engine's project, and what the link knows of it.
PROJECT = "bim/project.lapin"
STATE = "bim/state.json"
#: The ``ext`` key of a group that shows an element.
KEY = "bim"
#: The height of a level nothing stands above (metres).
TOP_HEIGHT = 3.0
#: A wall goes up to the first level at least this far above its own: a
#: pavement 10 cm over the ground is no ceiling.
LEAST_STOREY = 1.8
#: Two shapes closer than this (metres) are the same, near the origin.
SAME = 2e-4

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
    # Compared again: an engine just started may name the elements anew.
    found = link.compare(scene)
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

    def do(self, scene) -> None:
        link = of(scene)
        if self._work is not None:
            link.change(scene, self, self._work)
            self._work = None
            return
        if self._stepped:
            link.step("doc.redo")
        scene.materials.update(self._materials)
        for holder, _before, after in self._parts:
            holder.children = list(after)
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
        for holder, before, _after in self._parts:
            holder.children = list(before)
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
    """An element as the model shows it: its group, and what that was like
    when the engine last drew it or was told of it."""

    __slots__ = ("mark", "group", "key", "points", "size", "given")

    def __init__(self, mark, group, matrix, given=()) -> None:
        #: The ``{"id": …}`` its group carries: an id may be another after
        #: the engine started again.
        self.mark = mark
        self.group = group
        self.seen(matrix)
        self.points = _points(group.mesh, matrix)
        self.size = _size(group.mesh)
        #: The materials the engine gave its faces: any other is paint.
        self.given = list(given)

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
        #: The project the journal starts from (None: a new one), and as
        #: last read or written.
        self._opened: bytes | None = None
        self._package: bytes | None = None
        #: Whether the engine's project is newer than ``_package``.
        self._stale = False
        self._engine: Engine | None = None
        self._starting: Future | None = None
        #: ``[method, params, result]`` of every call that changed it.
        self._journal: list = []
        #: ``{id: node}``: levels, types, materials and elements.
        self.nodes: dict = {}
        #: ``{id: _Shown}``: the elements in the model.
        self.shown: dict = {}
        #: Every ``{"id": …}`` handed to a group.
        self._marks: list = []
        #: ``{id: the one it has now}``, for who read one before the engine
        #: was started again.
        self._renamed: dict = {}
        #: The engine's levels as it opened, the lowest first.
        self._first: list = []
        #: ``{level id: the engine's}``, and the engine's type of
        #: the next wall. An undone one stays: it is good again when
        #: it is done again.
        self.level_ids: dict = {}
        self.wall_type: str | None = None
        #: The document's levels when the engine last had them.
        self._synced: list = []
        #: What :meth:`catch_up` has to do to the groups, once the engine
        #: took its part.
        self._after = None
        #: ``{id: (clip, _Shown)}`` of the elements taken away, for one cut
        #: and pasted back.
        self._cut: dict = {}
        _links.add(self)

    # ---- the engine -----------------------------------------------------------
    @property
    def has_project(self) -> bool:
        return bool(self._opened or self._journal
                    or self._engine is not None)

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
                folder = find_engine()
                if folder is None:
                    raise EngineError(tr("The BIM engine is not installed"))
                engine = Engine(folder)
                _rehearse(engine)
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
        and told every call made since the document was opened, with the
        names this time gives. The journal stays as it is until that went
        well: a start that fails can be tried again."""
        if self._engine is not None and self._engine.alive:
            return
        if self._engine is not None:
            self._engine.close()
            self._engine = None
        self.warm()
        starting, self._starting = self._starting, None
        engine = starting.result()
        try:
            self._load(engine)
        except BaseException:
            engine.close()
            raise
        self._engine = engine

    def asleep(self) -> str | None:
        """Why the engine cannot be had, for the user; None once it is
        up."""
        try:
            self.ready()
        except EngineError as exc:
            return tr("BIM engine: {reason}", reason=exc)
        return None

    def _load(self, engine: Engine) -> None:
        engine.call("doc.undoLimit", limit=0)
        if self._opened is None:
            engine.call("project.new", storeys=[
                {"name": tr("Ground floor"), "elevation": 0.0,
                 "height": TOP_HEIGHT}])
        else:
            engine.call("project.openBytes", name="project.lapin",
                        data=base64.b64encode(self._opened).decode())
        nodes: dict = {}
        _read(nodes, engine.take_diffs())
        first = [s["id"] for s in _storeys(nodes)]
        renamed = dict(zip(self._first, first))

        def rename(v):
            return _renamed(v, renamed)

        def pair(a, b):
            if isinstance(a, dict) and isinstance(b, dict):
                for k in a:
                    pair(a[k], b.get(k))
            elif isinstance(a, list) and isinstance(b, list):
                for x, y in zip(a, b):
                    pair(x, y)
            elif isinstance(a, str) and isinstance(b, str) and a != b:
                renamed[a] = b
        journal = []
        try:
            for method, params, result in self._journal:
                params = rename(params)
                again = engine.call(method, **params)
                pair(result, again)
                journal.append([method, params, again])
        except EngineRefused as exc:
            raise EngineError(str(exc)) from exc
        _read(nodes, engine.take_diffs())
        if any(renamed.get(i, i) not in nodes for i in self.shown):
            raise EngineError(tr("The project could not be opened again"))
        self.nodes, self._first, self._journal = nodes, first, journal
        for mark in self._marks:
            mark["id"] = renamed.get(mark["id"], mark["id"])
        self.show_again(list(self.shown.values()))
        self._renamed = {**{old: renamed.get(new, new) for old, new
                            in self._renamed.items()}, **renamed}
        self._cut = {renamed.get(i, i): c for i, c in self._cut.items()}
        self.level_ids = rename(self.level_ids)
        self.wall_type = rename(self.wall_type)

    def _call(self, method: str, **params):
        result = self._engine.call(method, **params)
        self._journal.append([method, params, result])
        return result

    def run(self, command: str, **args):
        """One of the engine's commands, inside a :class:`BimCommand`."""
        args = self.now(args)
        out = self._call("doc.execute", command=command, args=args)
        _read(self.nodes, self._engine.diffs)
        return out

    def now(self, value):
        """``value`` with the ids in it as they are now."""
        return _renamed(value, self._renamed) if self._renamed else value

    def ask(self, query: str, **args):
        """One of the engine's queries."""
        self.ready()
        return self._engine.call("doc.query", name=query, args=args)

    def quantities(self, ids: list) -> dict:
        """``{id: its quantity sets}``."""
        self.ready()
        out: dict = {}
        for k in range(0, len(ids), 100):
            out.update(self._engine.call("quantities.many",
                                         ids=ids[k:k + 100]))
        return out

    def warmed(self) -> bool:
        """Whether :meth:`asleep` answers at once: the engine :meth:`warm`
        sent for came up, or could not."""
        return self.awake or (self._starting is not None
                              and self._starting.done())

    @property
    def awake(self) -> bool:
        """Whether the engine answers at once, without being started."""
        return self._engine is not None and self._engine.alive

    def step(self, method: str) -> None:
        """The engine's undo or redo of one step."""
        self.ready()
        self._call(method)
        _read(self.nodes, self._engine.take_diffs())
        self._stale = True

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
        state = {"levels": self.level_ids, "wall_type": self.wall_type,
                 "synced": self._synced,
                 "given": {i: s.given for i, s in self.shown.items()},
                 # Elements the engine has not followed yet.
                 "late": {i: [self.shown[i].points.tolist(),
                              self.shown[i].size] for i in late}}
        project = self._package
        if self._stale:
            try:
                self.ready()
                answer = self._engine.call("project.saveBytes",
                                           name="project.lapin")
                self._engine.take_diffs()
                project = self._package = base64.b64decode(answer["data"])
                self._stale = False
            except EngineError:
                project = self._opened
                state.update(first=self._first, calls=self._journal)
        out = {STATE: json.dumps(state).encode("utf-8")}
        if project is not None:
            out[PROJECT] = project
        return out

    def adopt(self, scene, files: dict) -> None:
        """Take a loaded document's ``files`` and the groups that show its
        elements."""
        state = json.loads(files[STATE])
        self._opened = self._package = files.get(PROJECT)
        self.level_ids = state["levels"]
        self.wall_type = state["wall_type"]
        self._synced = [tuple(lv) for lv in state["synced"]]
        self._first = state.get("first", [])
        self._journal = state.get("calls", [])
        self._stale = bool(self._journal)
        late = state["late"]
        for group, matrix, _holder in _marked(scene.groups):
            mark = group.ext[KEY]
            self._marks.append(mark)
            if mark["id"] not in self.shown:
                self.shown[mark["id"]] = _Shown(
                    mark, group, matrix, state["given"].get(mark["id"], ()))
        for i, (points, size) in late.items():
            shown = self.shown.get(i)
            if shown is None:                 # erased, and it was not told
                from core.group import Group
                shown = self.shown[i] = _Shown({"id": i}, Group(), None)
                self._marks.append(shown.mark)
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
            before = self._engine.call("doc.history")["undoCount"]
            told = len(self._journal)
            try:
                self._call("doc.begin", label="IngeTrazo")
                self._sync_levels(scene)
                self._sync_materials(scene)
                step.result = work(self, scene)
                self._call("doc.commit")
            except BaseException:
                # As if it had not been: an engine started again must not
                # be told half a change.
                del self._journal[told:]
                self._after = None
                for name in set(scene.materials) - known:
                    del scene.materials[name]
                if self._engine.alive:
                    self._engine.call("doc.rollback")
                    _read(self.nodes, self._engine.take_diffs())
                raise
            step._stepped = (self._engine.call("doc.history")["undoCount"]
                             > before)
        except EngineRefused as exc:
            raise CommandRejected(why(str(exc))) from exc
        except EngineError as exc:
            raise CommandRejected(tr("BIM engine: {reason}",
                                     reason=exc)) from exc
        drawn = _read(self.nodes, self._engine.take_diffs())
        self._stale = True
        step._shown = [shown, shown]
        after, self._after = self._after, None
        try:
            if after is not None:
                after(scene, step)
            for i, drawing in drawn.items():
                self._show(scene, step, i, drawing)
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

    # ---- levels ---------------------------------------------------------------
    def storey_at(self, scene, z: float) -> dict:
        """The engine's level that something at ``z`` stands on."""
        from core import levels
        z = levels.under(scene, z)
        return min(_storeys(self.nodes), key=lambda s: (
            abs(s["z"] - z) > SAME, s["id"] not in self.level_ids.values()))

    def top_of(self, storey) -> str | None:
        """The level a wall on ``storey`` goes up to."""
        ours = set(self.level_ids.values())
        return next((s["id"] for s in _storeys(self.nodes) if s["id"] in ours
                     and s["z"] >= storey["z"] + LEAST_STOREY), None)

    def level_at(self, z: float) -> str | None:
        """The document's level at exactly ``z``."""
        ours = set(self.level_ids.values())
        return next((s["id"] for s in _storeys(self.nodes) if s["id"] in ours
                     and abs(s["z"] - z) < 1e-3), None)

    def levels_changed(self, scene) -> bool:
        wanted = _wanted_levels(scene)
        return bool(wanted) and wanted != self._synced

    def _sync_levels(self, scene) -> None:
        """The engine's levels made the document's, each by its id."""
        wanted = _wanted_levels(scene)
        if not wanted:
            return
        have = {s["id"]: s for s in _storeys(self.nodes)}
        taken = {i for i in self.level_ids.values() if i in have}
        for level, _name, z in wanted:
            if self.level_ids.get(level) in have:
                continue
            # One the engine came with, at that height.
            own = next((i for i, s in have.items() if i not in taken
                        and abs(s["z"] - z) < SAME), None)
            if own is not None:
                self.level_ids[level] = own
                taken.add(own)
        changes = [(z - have[i]["z"], z, name, i)
                   for level, name, z in wanted
                   if (i := self.level_ids.get(level)) in have]
        # Those that rise from the top one down, those that sink from the
        # lowest up: no level passes through another.
        for rise, z, name, i in sorted(
                changes, key=lambda c: -c[1] if c[0] > 0 else c[1]):
            new = {}
            if name != have[i]["name"]:
                new["name"] = name
            if abs(rise) > 1e-6:
                new["elevation"] = z
            if new:
                self.run("storey.update", id=i, **new)
        for level, name, z in wanted:
            if self.level_ids.get(level) not in have:
                self.level_ids[level] = self.run(
                    "storey.create", name=name, elevation=z,
                    height=TOP_HEIGHT)["id"]
        # A level taken off the list stays in the engine while something
        # stands on it.
        keep = {self.level_ids[level] for level, _name, _z in wanted}
        keep |= {n.get("storeyId") for n in self.nodes.values()}
        empty = [i for i in have if i not in keep]
        if empty:
            self.run("element.delete", ids=empty)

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
    def show_again(self, shown: list) -> None:
        self.shown = {s.mark["id"]: s for s in shown}

    def _look(self, scene, part) -> dict:
        """The paint of one of the engine's parts: the document's material
        of that name, or the engine's colour."""
        node = self.nodes.get(part.get("material"))
        name = node["name"] if node else part.get("name")
        mine = scene.materials.get(name)
        if mine is not None:
            return mine.face_attrs()
        color = part["color"].lstrip("#")
        return {"mat": name, "color": tuple(int(color[k:k + 2], 16) / 255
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
        looks = {id(part): self._look(scene, part) for part in parts}
        mesh = _mesh_of(parts, lambda part: looks[id(part)])
        node = self.nodes[i]
        if shown is None:
            mark = {"id": i}
            self._marks.append(mark)
            # The engine calls a wall by the type it was drawn with, which
            # may change: it is a wall.
            name = tr("Wall") if node["type"] == "IfcWall" else node["name"]
            group = Group(mesh, name=name)
            group.ext = {KEY: mark}
            tag_group(group, node["type"], name)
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
                               sorted({a["mat"] for a in looks.values()}))
        step._changes.append((group, before, _state(scene, group)))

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
        for kind in (found.moved, found.copies):
            kind[:] = [(g, m, self.now(i), way) for g, m, i, way in kind]
        found.gone = self.now(found.gone)
        found.loose = [(g, self.now(i)) for g, i in found.loose]
        for old, new in renames:
            for i, n in list(self.nodes.items()):
                if n["type"] == "IfcMaterial" and n["name"] == old:
                    self.run("material.update", id=i, name=new)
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
        for i in found.gone:
            if i in self.nodes:
                self._cut[i] = (self.ask("clip.copy", ids=[i])["text"],
                                self.shown[i])
        dead = dict.fromkeys(found.gone + [i for _g, i in found.loose
                                           if i is not None])
        if dead:
            self.run("element.delete", ids=list(dead))

        def after(scene, step):
            def marked(group, mark):
                before = _state(scene, group)
                group.ext = {k: v for k, v in group.ext.items() if k != KEY}
                if mark is not None:
                    group.ext[KEY] = mark
                    self._marks.append(mark)
                group.ext = group.ext or None
                step._changes.append((group, before, _state(scene, group)))

            def given(i):
                return self.shown[i].given if i in self.shown else ()
            for holder, group, matrix, i, was in parts:
                # This copy of the component gets a wall of its own; the
                # rest of it stays shared.
                from core.group import copy_group
                mine = copy_group(group)
                mark = {"id": i}
                self._marks.append(mark)
                mine.ext = {**(mine.ext or {}), KEY: mark}
                before = list(holder.children)
                holder.children = [mine if c is group else c for c in before]
                step._parts.append((holder, before, list(holder.children)))
                self.shown[i] = _Shown(mark, mine, matrix, given(was))
            for group, matrix, i, was in made:
                mark = {"id": i}
                marked(group, mark)
                self.shown[i] = _Shown(mark, group, matrix, given(was))
            for group, matrix, i, _way in found.moved:
                self.shown[i] = _Shown(group.ext[KEY], group, matrix,
                                       given(i))
            for group, _i in found.loose:
                marked(group, None)
            for i in dead:
                del self.shown[i]
        self._after = after

    def _paste(self, source, way) -> str:
        """An element of another document, or one cut from this one
        (:func:`_from_source`), made here and taken where its group stands."""
        clip, shown = source
        low = float(shown.points[:, 2].min())
        z = low + way[2][2]
        made = self.run("clip.paste", text=clip(), storeys="active",
                        storeyId=self.storey_at(self.home(), z)["id"])["ids"][0]
        # On another level it stands at another height: brought to its own.
        here = min(float(part["positions"][2::3].min())
                   for d in self._engine.diffs for r in d["render"]
                   if r["nodeId"] == made for part in r["parts"])
        angle, center, (x, y, _z) = way
        return self._transform(made, (angle, center,
                                      (x, y, round(z - here, 5))))

    def _clip(self, i: str) -> str:
        """The element as text another project can take in."""
        text = self.ask("clip.copy", ids=[i])["text"]
        home = self.home()
        if home is None or home.bim is not self:
            self.close()                  # woken for this alone
        return text

    def _transform(self, i: str, way, copy: bool = False) -> str:
        """The element turned and shifted by ``way``, or a copy of it; the
        id of the one that stands there."""
        angle, center, (x, y, z) = way
        for args, needed in (
                ({"op": "rotate", "center": list(center), "angle": angle},
                 abs(angle) > 1e-5),
                ({"op": "move", "by": [x, y], "up": z},
                 copy or any((x, y, z)))):
            if needed:
                made = self.run("element.transform", ids=[i], copy=copy,
                                **args)
                if copy:
                    i, copy = made["ids"][0], False
        return i


def why(reason: str) -> str:
    """The engine's refusal in the user's language, those of every day."""
    import re
    for pattern, text in (
            (r"The opening.* overlap", tr("two openings would overlap")),
            (r"The opening.* does not fit", tr("an opening does not fit in "
                                               "the length of the wall")),
            (r"Split .* at least", tr("too close to the end of the wall: "
                                      "split it at least 5 cm from there"))):
        if re.search(pattern, reason):
            return text[0].upper() + text[1:]
    return tr("BIM engine: {reason}", reason=reason)


def _renamed(value, names: dict):
    if isinstance(value, dict):
        return {k: _renamed(x, names) for k, x in value.items()}
    if isinstance(value, (list, tuple)):
        return [_renamed(x, names) for x in value]
    return names.get(value, value) if isinstance(value, str) else value


def _from_source(i: str, group, matrix, but=None):
    """``((its clip as a call, its _Shown), way)`` of the element ``i`` that
    ``group`` is a copy of, in any document but the link ``but``; None when
    nobody knows it, or not in that shape."""
    for link in list(_links):
        if link is but:
            continue
        known = []
        if i in link.shown:
            known.append((lambda link=link: link._clip(i), link.shown[i]))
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


def _read(nodes: dict, diffs) -> dict:
    """``nodes`` brought up to date; ``{id: drawing or None}`` of what is
    drawn differently now."""
    drawn: dict = {}
    for d in diffs:
        for n in d.get("nodes") or ():
            nodes[n["id"]] = n
        for i in d.get("removedNodes") or ():
            nodes.pop(i, None)
        # What ties them: a wall to its type, a type to its layers.
        for r in d.get("relations") or ():
            nodes[r["id"]] = {"type": r["class"], "name": "", "props": {},
                              "relating": r["relating"],
                              "related": r["related"]}
        for i in d.get("removedRelations") or ():
            nodes.pop(i, None)
        for r in d.get("render") or ():
            drawn[r["nodeId"]] = r
        for i in d.get("renderRemoved") or ():
            drawn[i] = None
    return drawn


def _storeys(nodes: dict) -> list[dict]:
    """The engine's levels, the lowest first: ``id``, ``name``, ``z``."""
    return sorted(({"id": i, "name": n["name"],
                    "z": float(n["props"]["elevation"])}
                   for i, n in nodes.items()
                   if n["type"] == "IfcBuildingStorey"),
                  key=lambda s: s["z"])


def _wanted_levels(scene) -> list:
    """The document's levels, the lowest first: ``(id, name, height)``."""
    from core import levels
    return [(lv["id"], lv["name"], round(lv["z"], 6))
            for lv in reversed(levels.levels_of(scene))]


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
