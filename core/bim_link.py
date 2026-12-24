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


def of(scene) -> "BimLink":
    """The document's link, made when it has none."""
    if scene.bim is None:
        scene.bim = BimLink()
    return scene.bim


def attach(scene, files: dict | None) -> None:
    """The document just loaded came with these ``files`` of
    :meth:`BimLink.files` (None: without any)."""
    close(scene)
    if files:
        scene.bim = BimLink()
        scene.bim.adopt(scene, files)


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
        return _strangers(scene)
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


def _strangers(scene) -> tuple:
    """Elements of another document, pasted or inserted in one with no BIM
    project: plain groups here."""
    from core.group import Group
    from core.history import SetGroupExtCommand
    made = []
    for top in [g for g in scene.selection if isinstance(g, Group)]:
        for group, _matrix, _free in _marked([top]):
            made.append(SetGroupExtCommand(group, KEY, None))
            made[-1].do(scene)
    return made, (tr("An object of another project: it is a plain group "
                     "here") if made else None)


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
    from core.history import ReshareDefinitionCommand, ReshareInstanceCommand
    if isinstance(cmd, (ReshareDefinitionCommand, ReshareInstanceCommand)):
        for c in cmd.inner:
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


def _carry_paint(old, new, before, after, look) -> None:
    """What the user painted on ``old`` stays on ``new``: a face takes the
    paint of the one it stood on, where that is not what the engine gives.
    ``before`` and ``after`` are the meshes' matrices."""
    paints = ("color", "texture", "opacity", "mat")

    def laid(mesh, matrix):
        for f in mesh.faces:
            pts = np.array([v.position.toTuple() for v in f.loop])
            if matrix is not None:
                m = np.array(matrix.data(), dtype=float).reshape(4, 4).T
                pts = pts @ m[:3, :3].T + m[:3, 3]
            n = np.cross(pts - pts[0], np.roll(pts, -1, 0) - pts[0]).sum(0)
            yield f, pts, n / (np.linalg.norm(n) or 1.0)
    given = [{k: a.get(k) for k in paints} for a in look]
    painted = [(f, p, n) for f, p, n in laid(old, before)
               if {k: f.attrs.get(k) for k in paints} not in given]
    if not painted:
        return
    for f, pts, n in laid(new, after):
        middle = pts.mean(0)
        for g, was, m in painted:
            if (n @ m > 0.9999 and abs((was[0] - middle) @ n) < 1e-3
                    and (was.min(0) - 1e-3 <= middle).all()
                    and (middle <= was.max(0) + 1e-3).all()):
                for k in paints:
                    f.attrs.pop(k, None)
                f.attrs.update({k: g.attrs[k] for k in paints
                                if k in g.attrs})
                break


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
    """An element as the model shows it: its group, and what that was like
    when the engine last drew it or was told of it."""

    __slots__ = ("mark", "group", "key", "points", "size")

    def __init__(self, mark, group, matrix) -> None:
        #: The ``{"id": …}`` its group carries: an id may be another after
        #: the engine started again.
        self.mark = mark
        self.group = group
        self.seen(matrix)
        self.points = _points(group.mesh, matrix)
        self.size = _size(group.mesh)

    def seen(self, matrix) -> None:
        self.key = _place_key(self.group, matrix)


def _size(mesh) -> list:
    return [len(mesh.faces), len(mesh.edges)]


def _place_key(group, matrix):
    return (id(group.mesh), group.mesh._mut_serial, *_size(group.mesh),
            None if matrix is None else tuple(matrix.data()))


class _Found:
    """What :meth:`BimLink.compare` found: ``gone`` ids, ``moved`` and
    ``copies`` as ``(group, matrix, id, way)``, and ``loose`` groups as
    ``(group, id)``, the id None for one the engine keeps."""

    def __init__(self) -> None:
        self.gone, self.moved, self.copies, self.loose = [], [], [], []
        self.notice = None

    def __bool__(self) -> bool:
        return bool(self.gone or self.moved or self.copies or self.loose)


class BimLink:
    def __init__(self) -> None:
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
        #: The engine's levels as it opened, the lowest first.
        self._first: list = []
        #: ``{level id: the engine's}``, and the engine's type of
        #: :data:`WALL_LAYERS`. An undone one stays: it is good again when
        #: it is done again.
        self.level_ids: dict = {}
        self.wall_type: str | None = None
        #: The document's levels when the engine last had them.
        self._synced: list = []
        #: What :meth:`catch_up` has to do to the groups, once the engine
        #: took its part.
        self._after = None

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
        self.level_ids = rename(self.level_ids)
        self.wall_type = rename(self.wall_type)

    def _call(self, method: str, **params):
        result = self._engine.call(method, **params)
        self._journal.append([method, params, result])
        return result

    def run(self, command: str, **args):
        """One of the engine's commands, inside a :class:`BimCommand`."""
        out = self._call("doc.execute", command=command, args=args)
        _read(self.nodes, self._engine.diffs)
        return out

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
        for group, matrix, _free in _marked(scene.groups):
            mark = group.ext[KEY]
            self._marks.append(mark)
            if mark["id"] not in self.shown:
                self.shown[mark["id"]] = _Shown(mark, group, matrix)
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
        except (EngineError, EngineRefused) as exc:
            raise CommandRejected(tr("BIM engine: {reason}",
                                     reason=exc)) from exc
        drawn = _read(self.nodes, self._engine.take_diffs())
        self._stale = True
        self._synced = _wanted_levels(scene)
        if self._after is not None:
            self._after(scene, step)
            self._after = None
        for i, drawing in drawn.items():
            self._show(scene, step, i, drawing)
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
        looks = {id(part): self._look(scene, part) for part in parts}
        mesh = _mesh_of(parts, lambda part: looks[id(part)])
        node = self.nodes[i]
        if shown is None:
            mark = {"id": i}
            self._marks.append(mark)
            group = Group(mesh, name=node["name"])
            group.ext = {KEY: mark}
            tag_group(group, node["type"], node["name"])
            scene.groups.append(group)
            before = None
        else:
            mark, group = shown.mark, shown.group
            before = _state(scene, group)
            inside = _parent_matrix(scene, group)
            old = (group.xform if inside is None else
                   inside if group.xform is None else inside * group.xform)
            _carry_paint(group.mesh, mesh, old, None, looks.values())
            if inside is not None:
                from core.group import transformed_mesh
                mesh = transformed_mesh(mesh, inside.inverted()[0])
            group.mesh, group.xform = mesh, None
        self.shown[i] = _Shown(mark, group, _parent_matrix(scene, group))
        step._changes.append((group, before, _state(scene, group)))

    # ---- following ------------------------------------------------------------
    def compare(self, scene) -> _Found:
        """What the model did to the elements that the engine does not know
        yet."""
        out, found = _Found(), {}
        for group, matrix, free in _marked(scene.groups):
            found.setdefault(element_id(group), []).append(
                (group, matrix, free))
        out.gone = [i for i in self.shown if i not in found]
        by_hand = tr("Edited as a plain group: it is out of the BIM tables "
                     "now")
        for i, groups in found.items():
            shown = self.shown.get(i)
            if shown is None:
                out.loose += [(g, None) for g, _m, _f in groups]
                out.notice = tr("An object of another project: it is a "
                                "plain group here")
                continue
            within = [g for g, _m, free in groups if not free]
            if within:
                # An element stands in one place; a component in many.
                groups = [x for x in groups if x[2]]
                out.loose += [(g, None if groups else i) for g in
                              {id(g): g for g in within}.values()]
                out.notice = tr("Part of a component: it is out of the BIM "
                                "tables now")
                if not groups:
                    continue
            own = next((g for g, _m, _f in groups if g is shown.group),
                       groups[0][0])
            for group, matrix, _free in groups:
                if (group is shown.group
                        and _place_key(group, matrix) == shown.key):
                    continue
                way = (rigid(shown.points, _points(group.mesh, matrix))
                       if _size(group.mesh) == shown.size else None)
                if way is None:
                    out.loose.append((group, i if group is own else None))
                    out.notice = by_hand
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
            for i, n in list(self.nodes.items()):
                if n["type"] == "IfcMaterial" and n["name"] == old:
                    self.run("material.update", id=i, name=new)
        # Copies first: they are taken from where the engine has the
        # original, which may have moved too.
        made = [(group, matrix, self._transform(i, way, copy=True))
                for group, matrix, i, way in found.copies]
        for _group, _matrix, i, way in found.moved:
            if not _still(way):
                self._transform(i, way)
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
            for i in dead:
                del self.shown[i]
            for group, _i in found.loose:
                marked(group, None)
            for group, matrix, i in made:
                mark = {"id": i}
                marked(group, mark)
                self.shown[i] = _Shown(mark, group, matrix)
            for group, matrix, i, _way in found.moved:
                self.shown[i] = _Shown(group.ext[KEY], group, matrix)
        self._after = after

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


def _marked(groups, base=None, free=True):
    """``(group, world matrix, free)`` of every group among ``groups`` that
    shows an element, however deep; ``free`` False in a component."""
    for group in groups:
        matrix = group.xform
        if base is not None:
            matrix = base if matrix is None else base * matrix
        alone = free and not group.is_component()
        if element_id(group) is not None:
            yield group, matrix, alone
        if group.children:
            yield from _marked(group.children, matrix, alone)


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


def _wall_type(link: BimLink, scene) -> str:
    """The project's wall type of :data:`WALL_LAYERS`, made when it has
    none."""
    if link.wall_type not in link.nodes:
        core = max(t for _n, _c, t in WALL_LAYERS)
        layers = []
        for name, color, thickness in WALL_LAYERS:
            link.material(scene, tr(name), color)
            layers.append({"material": tr(name), "thickness": thickness,
                           "core": thickness == core})
        link.wall_type = link.run("architecture.createWallType",
                                  name=tr("Wall 20 cm"), layers=layers)["id"]
    return link.wall_type


def add_wall(a, b, z: float) -> BimCommand:
    """A wall from ``a`` to ``b`` (x, y) on the level at ``z``, up to the
    next one."""
    def work(link, scene):
        storey = link.storey_at(scene, z)
        top = link.top_of(storey)
        return link.run("architecture.addWall", storeyId=storey["id"],
                        typeId=_wall_type(link, scene), x1=a[0], y1=a[1],
                        x2=b[0], y2=b[1],
                        **({"top": top} if top else
                           {"top": "unconnected", "height": TOP_HEIGHT}))
    return BimCommand(work)
