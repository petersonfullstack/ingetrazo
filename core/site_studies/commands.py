# SPDX-License-Identifier: GPL-3.0-or-later
"""Putting a study (core.site_studies) in a terrain and changing it."""
from __future__ import annotations

import copy

from core import site_studies as studies
from core.history import Command, CommandRejected
from core.i18n import tr
from core.terrain_platform import AddWorkCommand


def _named(terrain, name: str) -> str:
    names = {c.name for c in terrain.children or ()}
    return next(n for n in (f"{name} {k}" for k in range(1, 9999))
                if n not in names)


class _Others:
    """The studies that look at the rest, made again with a change to one of
    them, and back."""

    def __init__(self, terrain, group) -> None:
        self.terrain = terrain
        self.those = [g for g in studies.studies_of(terrain)
                      if g is not group and studies.kind_of(g).sees]
        self.before = [g.mesh.capture_state() for g in self.those]
        self.after = None

    def now(self) -> None:
        if self.after is None:
            studies.redraw(self.terrain, self.those)
            self.after = [g.mesh.capture_state() for g in self.those]
        else:
            self._put(self.after)

    def back(self) -> None:
        self._put(self.before)

    def _put(self, states) -> None:
        for g, state in zip(self.those, states):
            g.mesh.restore_state(state)


class AddStudyCommand(AddWorkCommand):
    """A study of the ``kind`` in the terrain, with what was drawn for it."""

    def __init__(self, terrain, kind: str, **values) -> None:
        super().__init__(terrain)
        self.kind = studies.kinds()[kind]
        self.data = {**studies.defaults(self.kind), **values, "kind": kind}
        self._scene = self._others = None

    def do(self, scene) -> None:
        self._scene = scene
        if self._others is None:
            self._others = _Others(self.terrain, None)
        super().do(scene)
        self._others.now()

    def undo(self, scene) -> None:
        super().undo(scene)
        self._others.back()

    def make(self):
        on, d = studies.Ground(self.terrain, self._scene), self.data
        if self.kind.from_road and not d.get("pts"):
            d = {**d, "pts": self.taken(on, d)}
        d = self.kind.start(on, d)
        group = self.nested(_named(self.terrain, tr(self.kind.name)),
                            {studies.KEY: d})
        out = studies.made(self.terrain, group)
        if not (out.solids or out.flat or out.lines or out.tables
                or self.kind.digs):
            raise CommandRejected((out.notes or [
                tr("There is nothing to draw there")])[0])
        group.mesh.restore_state(studies.mesh_of(out).capture_state())
        return group


    def taken(self, on, d) -> list:
        """The line of the road it was given."""
        import shapely

        from core import roads
        road = on.road(d.pop("road", None))
        if road is None:
            raise CommandRejected(tr("The road it followed is gone"))
        if self.kind.from_road == "corners":
            return [list(p[:2]) for p in roads.data(road[0])["pis"]]
        return [list(p) for p in shapely.simplify(shapely.LineString(
            civil_line(road)), 0.02).coords]


def civil_line(road) -> list:
    from core import civil
    return [p[:2] for p in civil.call("alignment", road=road[1],
                                      seg=2)["line"]]


class EditStudyCommand(Command):
    """Other values for a study."""

    keeps_paint = True

    def __init__(self, terrain, group, **values) -> None:
        self.terrain, self.group, self.values = terrain, group, values
        self._before = self._after = self._others = None

    def do(self, scene) -> None:
        from core import terrain_platform as tp
        g = self.group
        if self._others is None:
            self._others = _Others(self.terrain, g)
        if self._after is None:
            self._before = g.ext, g.mesh.capture_state()
            try:
                g.ext = {**g.ext, studies.KEY: {
                    **studies.data(g), **copy.deepcopy(self.values)}}
                g.mesh.restore_state(studies.mesh_of(studies.made(
                    self.terrain, g)).capture_state())
            except Exception:
                g.ext = self._before[0]
                g.mesh.restore_state(self._before[1])
                raise
            self._after = g.ext, g.mesh.capture_state()
        else:
            g.ext = self._after[0]
            g.mesh.restore_state(self._after[1])
        self._others.now()
        tp._dirty(scene)

    def undo(self, scene) -> None:
        from core import terrain_platform as tp
        self.group.ext = self._before[0]
        self.group.mesh.restore_state(self._before[1])
        self._others.back()
        tp._dirty(scene)


class LastCommand(Command):
    """A work laid over the others: it is the last to change the ground."""

    keeps_paint = True

    def __init__(self, terrain, group) -> None:
        self.terrain, self.group = terrain, group
        self._at = terrain.children.index(group)

    def do(self, scene) -> None:
        from core import terrain_platform as tp
        self.terrain.children.remove(self.group)
        self.terrain.children.append(self.group)
        tp._dirty(scene)

    def undo(self, scene) -> None:
        from core import terrain_platform as tp
        self.terrain.children.remove(self.group)
        self.terrain.children.insert(self._at, self.group)
        tp._dirty(scene)
