# SPDX-License-Identifier: GPL-3.0-or-later
"""Topography ▸ the studies (core/site_studies): what each asks to be drawn on
the ground — a line, an outline, places, a network, or a road to click — and
Enter works it out. What is already selected and serves is taken at once."""
from __future__ import annotations

import math

from PySide6.QtCore import Qt
from PySide6.QtGui import QVector3D

from core import civil, roads
from core import site_studies as studies
from core.i18n import tr
from core.site_studies.commands import AddStudyCommand, EditStudyCommand
from tools.base import Tool, ToolContext
from tools.road import (_high, ground_under, local, selected_line,
                        the_terrain, world)

#: How near a place already there a click is taken as on it, in pixels.
NEAR_PX = 12
#: What to do for each way of drawing, before and after the first click.
SAYS = {
    "line": "click along the line, or a road",
    "area": "click its corners",
    "points": "click each place",
    "two": "click the two places",
    "net": "click along the pipes; start on one to go on from it",
    "road": "click the road",
}


def put(viewport, terrain, kind: str, **values) -> bool:
    """A study made, selected and on show."""
    command = AddStudyCommand(terrain, kind, **values)
    if not viewport.history.execute(command):
        viewport.flash_status(viewport.history.last_rejected
                              or viewport.history.last_error or "", 7000)
        return False
    show(viewport, command.group)
    return True


def show(viewport, group) -> None:
    viewport.scene.select([group])
    window = viewport.window()
    if hasattr(window, "show_road"):
        window.show_road(group, 4)
    viewport.notify_scene_changed()
    viewport.update()


def outline_of(scene) -> list:
    """The outline of what is selected, in its terrain: a platform or a
    block of lots; empty with nothing that has one."""
    from core import lots
    from core import terrain_platform as tp
    for work in scene.selection if len(scene.selection) == 1 else ():
        if tp.is_platform(work):
            got = tp.describe(work)
            return [list(p) for p in got[0]] if got else []
        if lots.is_block(work):
            return [list(p) for p in lots.data(work)["outline"]]
    return []


def road_at(terrain, at):
    """The road at a place, whatever is drawn over it."""
    for road in roads.roads_of(terrain):
        d = roads.data(road)
        got = civil.call("stationOf", road=roads.asked("r", d), at=[at])
        if got and got[0] and not got[0]["outside"] and abs(
                got[0]["off"]) <= roads.half_width(d):
            return road
    return None


def at_once(viewport, kind) -> bool:
    """The study from what is selected, where that is enough."""
    scene = viewport.scene
    terrain = the_terrain(scene)
    if terrain is None:
        return False
    if kind.pick == "none":
        return put(viewport, terrain, kind.key)
    chosen = list(scene.selection)
    if kind.pick in ("road", "line") and len(chosen) == 1 and roads.is_road(
            chosen[0]):
        return put(viewport, terrain, kind.key, road=chosen[0].uid)
    if kind.pick == "area":
        ring = outline_of(scene)
        if len(ring) > 2:
            return put(viewport, terrain, kind.key, pts=ring)
    line = [local(terrain, p) for p in selected_line(scene)] \
        if kind.pick in ("line", "area", "two") else []
    if len(line) < {"line": 2, "area": 3, "two": 2}.get(kind.pick, 2):
        return False
    if kind.pick == "two":
        line = [line[0], line[-1]]
    if kind.pick == "area" and math.dist(line[0], line[-1]) < 1e-3:
        line = line[:-1]
    return put(viewport, terrain, kind.key, pts=[list(p) for p in line])


class StudyTool(Tool):
    name = "Study of the Terrain"
    description = "What is asked for is drawn on the ground; Enter works it out."
    vcb_label = "Length"
    allow_inferences = False
    wireframe_color = (0.09, 0.36, 0.72, 1.0)

    def __init__(self) -> None:
        self.kind = None
        self._reset()

    def _reset(self) -> None:
        self.terrain = self.start_point = self._hover = None
        self.points: list = []
        self._lines: list = []

    def on_activate(self, viewport) -> None:
        self._reset()

    def on_deactivate(self, viewport) -> None:
        self._reset()

    def on_cancel(self, viewport) -> None:
        self._reset()
        viewport.update()

    def status_clause(self) -> str:
        if self.kind is None:
            return ""
        return f"{tr(self.kind.name)}: {tr(SAYS[self.kind.pick])}"

    def rubber_band_lines(self):
        return self._lines

    def _network(self, viewport, terrain, at):
        """``(network, node)`` of this kind under the place ``at``."""
        if self.kind.pick != "net":
            return None
        here = viewport._world_to_pixel(world(
            terrain, *at, _high(terrain, [at])[0]))
        if here is None:
            return None
        for group in studies.studies_of(terrain):
            d = studies.data(group)
            if d["kind"] != self.kind.key:
                continue
            for k, z in enumerate(_high(terrain, d["pts"])):
                p = viewport._world_to_pixel(world(
                    terrain, *d["pts"][k][:2], z))
                if p and math.hypot(p[0] - here[0],
                                    p[1] - here[1]) < NEAR_PX:
                    return group, k
        return None

    def on_hover(self, ctx: ToolContext) -> None:
        if self.points:
            self._hover = local(self.terrain, ctx.world)
            self._show()
        ctx.viewport.update()

    def _show(self) -> None:
        points = [*self.points, *([self._hover] if self._hover else [])]
        if self.kind.pick == "area" and len(points) > 2:
            points.append(points[0])
        if self.kind.pick == "points":
            self._lines = []
            for x, y in points:
                z, = _high(self.terrain, [(x, y)])
                self._lines += [(world(self.terrain, x, y, z),
                                 world(self.terrain, x, y, z + 2.0))]
            return
        from core.site_studies.shapes import dense
        spots = dense(points, 3.0) if len(points) > 1 else []
        line = [world(self.terrain, x, y, z + 0.05) for (x, y), z in
                zip(spots, _high(self.terrain, spots))] if spots else []
        self._lines = list(zip(line, line[1:]))

    def on_click(self, ctx: ToolContext) -> None:
        viewport = ctx.viewport
        if self.terrain is None:
            terrain = ground_under(viewport, ctx.screen)
            if terrain is None:
                viewport.flash_status(tr("Click on a terrain"))
                return
            road = (road_at(terrain, local(terrain, ctx.world))
                    if self.kind.pick in ("road", "line") else None)
            if road is not None:
                put(viewport, terrain, self.kind.key, road=road.uid)
                self._reset()
                return
            if self.kind.pick == "road":
                viewport.flash_status(tr("Click on a road"))
                return
            self.terrain = terrain
        self._add(viewport, local(self.terrain, ctx.world), ctx.world)

    def _add(self, viewport, at, there) -> None:
        if self.points and math.dist(at, self.points[-1]) < 0.05:
            return
        known = self._network(viewport, self.terrain, at)
        if known:
            at = tuple(studies.data(known[0])["pts"][known[1]][:2])
        if (self.kind.pick == "area" and len(self.points) > 2
                and self._near(viewport, self.points[0], there)):
            self.finish(viewport)
            return
        self.points.append(at)
        self.start_point = QVector3D(there)
        if self.kind.pick == "two" and len(self.points) == 2:
            self.finish(viewport)
        else:
            self._show()

    def _near(self, viewport, at, there) -> bool:
        p = viewport._world_to_pixel(world(
            self.terrain, *at, _high(self.terrain, [at])[0]))
        q = viewport._world_to_pixel(there)
        return p is not None and q is not None and math.dist(
            p[:2], q[:2]) < NEAR_PX

    def on_double_click(self, ctx: ToolContext) -> None:
        self.finish(ctx.viewport)

    def on_value(self, viewport, value) -> bool:
        if isinstance(value, tuple) or not self.points or self._hover is None:
            return False
        a, b = self.points[-1], self._hover
        long = math.dist(a, b)
        if value <= 0 or long < 1e-6:
            return False
        at = tuple(p + (q - p) / long * value for p, q in zip(a, b))
        self._add(viewport, at, world(self.terrain, *at, 0.0))
        viewport.update()
        return True

    def on_key(self, viewport, key: int, modifiers) -> bool:
        if key in (Qt.Key_Return, Qt.Key_Enter) and self.points:
            self.finish(viewport)
            return True
        if key == Qt.Key_Backspace and self.points:
            self.points.pop()
            self._show()
            viewport.update()
            return True
        return super().on_key(viewport, key, modifiers)

    def value_label(self):
        if (not self.points or self._hover is None
                or self.kind.pick == "points"):
            return None
        from core.units import fmt_len
        return (fmt_len(math.dist(self.points[-1], self._hover)),
                self.start_point)

    def finish(self, viewport) -> None:
        terrain, points = self.terrain, [list(p) for p in self.points]
        least = {"area": 3, "points": 1}.get(self.kind.pick, 2)
        if len(points) < least:
            viewport.flash_status(tr("It needs {n} points at least",
                                     n=least), 5000)
            return
        if self.kind.pick != "net":
            self._reset()
            put(viewport, terrain, self.kind.key, pts=points)
            return
        known = next((got for got in (self._network(viewport, terrain, p)
                                      for p in points) if got), None)
        self._reset()
        if known is None:
            put(viewport, terrain, self.kind.key, **joined(
                {"pts": [], "links": []}, points))
            return
        group = known[0]
        if viewport.history.execute(EditStudyCommand(terrain, group, **joined(
                studies.data(group), points))):
            show(viewport, group)


def joined(d: dict, line) -> dict:
    """The nodes and the links of a network with one more line in it."""
    pts, links = [list(p) for p in d["pts"]], [list(q) for q in d["links"]]
    before = None
    for p in line:
        k = next((i for i, q in enumerate(pts)
                  if math.dist(p[:2], q[:2]) < 0.02), None)
        if k is None:
            pts.append(list(p))
            k = len(pts) - 1
        if before is not None and before != k and [before, k] not in links:
            links.append([before, k])
        before = k
    return {"pts": pts, "links": links}
