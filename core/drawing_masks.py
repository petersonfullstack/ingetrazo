# SPDX-License-Identifier: GPL-3.0-or-later
"""The drawings (DXF, DWG) laid under each storey to draw the structure over
them. Each is a locked object at the height of its level, with what it is of
in its ``ext``: points are caught on it, nothing in it is changed; read again
from its file, it stays where it was put, as big as it was made, with the same
layers put away."""
from __future__ import annotations

import hashlib
import math
from pathlib import Path

import numpy as np
from PySide6.QtGui import QMatrix4x4, QVector3D

from core import levels
from core.dynamic.document import SwapGroupCommand
from core.group import Group, copy_group, iter_placements, visible_placements
from core.history import (Command, CommandRejected, CompoundCommand,
                          DeleteGroupCommand)
from core.i18n import tr
from formats.recenter import RECENTER_BEYOND_M

#: What a mask says of itself, in ``group.ext``: ``level``, ``path``,
#: ``unit`` (metres in a unit of the file), ``offset`` (what was taken off the
#: coordinates of a survey), ``z`` (how high its level was when it was put
#: there) and ``off`` (the layers put away).
KEY = "mask"
#: What is taken off the X and Y of the files of a work drawn at the
#: coordinates of a survey, in ``scene.plugin_data``: one for them all.
SURVEY = "survey_offset"


def of(scene) -> list[Group]:
    """The masks of a document, the highest level first."""
    high = {lv["id"]: lv["z"] for lv in levels.levels_of(scene)}
    return sorted((g for g in scene.groups if (g.ext or {}).get(KEY)),
                  key=lambda g: (-high.get(g.ext[KEY]["level"], 0.0), g.name))


def survey(scene) -> tuple:
    """What is taken off the coordinates of a survey in a document, () where
    no file had any."""
    return tuple((scene.plugin_data or {}).get(SURVEY) or ())


def _stood(group) -> float:
    """How high the level of a mask was when it was put there."""
    return float(group.ext[KEY].get("z", group.xform.column(3).z()))


def _read(path, unit: float, name: str, doc=None) -> tuple[Group, list]:
    """A drawing as an object with one in it for each layer, and what was
    taken off its coordinates."""
    from core.scene import Scene
    from formats.dxf_in import load_dxf
    apart = Scene()
    got = load_dxf(apart, path, scale=unit, doc=doc, name=name)
    by: dict = {}
    for g in list(apart.groups):
        by.setdefault(g.layer or "0", []).append(g)
        g.layer = None
    whole = Group(name=name)
    rows = []
    for layer in sorted(by):
        row = Group(name=layer)
        row.adopt(by[layer])
        rows.append(row)
    whole.adopt(rows)
    whole.locked = True
    return whole, [float(v) for v in got.get("offset") or (0, 0, 0)]


def _height(scene, level: str) -> float:
    z = next((lv["z"] for lv in levels.levels_of(scene)
              if lv["id"] == level), None)
    if z is None:
        raise CommandRejected(tr("The project has no such level"))
    return float(z)


class AddMask(Command):
    """A drawing under a level, locked."""

    def __init__(self, scene, level: str, path, read, unit: float,
                 doc=None) -> None:
        """``path`` is the file of the user; ``read`` the DXF it is read
        from, the same unless it is a DWG."""
        path = Path(path)
        self.group, off = _read(read, unit, path.stem, doc)
        at = QMatrix4x4()
        z = _height(scene, level)
        at.translate(0, 0, z)
        # Beside what came before it from the same survey.
        first = survey(scene)
        if first and any(off[:2]):
            x, y = (a - b for a, b in zip(off, first))
            if math.hypot(x, y) < RECENTER_BEYOND_M:
                at.translate(x, y, 0)
        self.group.xform = at
        self.group.ext = {KEY: {"level": level, "path": str(path),
                                "unit": float(unit), "offset": off, "z": z,
                                "off": []}}

    def do(self, scene) -> None:
        self._data = scene.plugin_data
        off = self.group.ext[KEY]["offset"][:2]
        if any(off) and not survey(scene):
            # The first of a survey: the next files go by it.
            scene.plugin_data = {**(self._data or {}), SURVEY: list(off)}
        scene.groups.append(self.group)
        scene.version += 1

    def undo(self, scene) -> None:
        scene.plugin_data = self._data
        scene.groups.remove(self.group)
        scene.selection.discard(self.group)
        scene.version += 1


def _other(group, **more) -> Group:
    """The same mask with something else said of it."""
    new = copy_group(group)
    new.uid, new.locked, new.hidden = group.uid, group.locked, group.hidden
    new.ext = {**(group.ext or {}), KEY: {**group.ext[KEY], **more}}
    return new


def again(group, read, doc=None) -> SwapGroupCommand:
    """``group`` read again from ``read``, where it was and as it was."""
    own = group.ext[KEY]
    new, off = _read(read, own["unit"], group.name, doc)
    shift = QMatrix4x4(group.xform)
    # What is taken off a survey may be another now: it stays on its place.
    shift.translate(*(a - b for a, b in zip(off, own["offset"])))
    new.xform = shift
    new.uid, new.locked, new.hidden = group.uid, group.locked, group.hidden
    new.ext = {**group.ext, KEY: {**own, "offset": off}}
    for c in new.children:
        c.hidden = c.name in own["off"]
    return SwapGroupCommand(group, lambda _scene: new)


def show(group, off) -> SwapGroupCommand:
    """The layers ``off`` put away, the others shown."""
    new = _other(group, off=sorted(off))
    for c in new.children:
        c.hidden = c.name in off
    return SwapGroupCommand(group, lambda _scene: new)


def visible(group, on: bool) -> SwapGroupCommand:
    new = _other(group)
    new.hidden = not on
    return SwapGroupCommand(group, lambda _scene: new)


def to_level(scene, group, level: str) -> SwapGroupCommand:
    """The mask under another level."""
    now = _height(scene, level)
    before = _stood(group)
    new = _other(group, level=level, z=now)
    up = QMatrix4x4()
    up.translate(0, 0, now - before)
    new.xform = up * group.xform
    return SwapGroupCommand(group, lambda _scene: new)


def follow(scene) -> list:
    """After a change: the masks of a level that went up or down go with it.
    The commands come back applied, for the history to fold into the same
    step."""
    high = {lv["id"]: float(lv["z"]) for lv in levels.items_of(scene)}
    out = []
    for g in [g for g in scene.groups if (g.ext or {}).get(KEY)]:
        own = g.ext[KEY]
        was = _stood(g)
        if abs(high.get(own["level"], was) - was) > 1e-6:
            step = to_level(scene, g, own["level"])
            step.do(scene)
            out.append(step)
    return out


def copied(scene, group, level: str) -> Command:
    """The same drawing under one more level."""
    new = to_level(scene, group, level)._make_new(scene)
    new.uid = copy_group(group).uid

    class Copy(Command):
        def do(self, scene) -> None:
            scene.groups.append(new)
            scene.version += 1

        def undo(self, scene) -> None:
            scene.groups.remove(new)
            scene.selection.discard(new)
            scene.version += 1
    return Copy()


def sized(group, measured: float, true: float) -> SwapGroupCommand:
    """The mask made so much bigger that what measures ``measured`` in it is
    ``true``, about its own origin."""
    if measured <= 0 or true <= 0:
        raise CommandRejected(tr("Say what it measures and what it is"))
    new = _other(group)
    m = QMatrix4x4(group.xform)
    m.scale(true / measured)
    new.xform = m
    return SwapGroupCommand(group, lambda _scene: new)


def moved(group, at: tuple, to: tuple, turn: float = 0.0) -> SwapGroupCommand:
    """The mask with its point ``at`` of the plan taken to ``to`` and turned
    ``turn`` degrees about it, against the clock."""
    m = QMatrix4x4()
    m.translate(to[0], to[1], 0)
    m.rotate(turn, 0, 0, 1)
    m.translate(-at[0], -at[1], 0)
    new = _other(group)
    new.xform = m * group.xform
    return SwapGroupCommand(group, lambda _scene: new)


def remove(groups) -> CompoundCommand:
    return CompoundCommand([DeleteGroupCommand(g) for g in groups])


def scale_of(group) -> float:
    """How much bigger than its file, in its unit, a mask is."""
    x = group.xform.mapVector(QVector3D(1, 0, 0))
    return math.hypot(x.x(), x.y(), x.z())


def by_layer(g) -> dict:
    """The lines of each layer of a mask, those put away too."""
    return {c.name: np.concatenate(got) for c in g.children if (
        got := _lines(iter_placements(c, g.xform)))}


def lines_of(scene, g) -> list[np.ndarray]:
    """The lines of a mask in the layers that show, in the plan: ``(n, 2,
    2)`` of each object in it."""
    return _lines(visible_placements(scene, g))


def _lines(placed) -> list[np.ndarray]:
    out = []
    for part, m in placed:
        edges = part.mesh.edges
        if not edges:
            continue
        p = np.array([[q.x(), q.y(), q.z()] for e in edges for q in (
            e.v0.position, e.v1.position)], float)
        if m is not None:
            a = np.array(m.copyDataTo(), float).reshape(4, 4)
            p = p @ a[:3, :3].T + a[:3, 3]
        out.append(p[:, :2].reshape(-1, 2, 2))
    return out


def lines(scene, level: str) -> list[np.ndarray]:
    """Those of the masks of a level that show."""
    return [p for g in of(scene) if g.ext[KEY]["level"] == level
            and scene.entity_visible(g) for p in lines_of(scene, g)]


def sign(scene, level: str) -> list:
    """What the lines of a level hang on."""
    return [hashlib.sha1(np.round(p, 4).tobytes()).hexdigest()[:12]
            for p in lines(scene, level)]
