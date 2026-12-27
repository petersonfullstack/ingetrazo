# SPDX-License-Identifier: GPL-3.0-or-later
"""Topography ▸ Lots: a click inside a block that roads close all round
divides it into lots; anywhere else the block is drawn corner by corner and
Enter closes it. ``front;depth`` typed before says how large they are."""
from __future__ import annotations

import math

from PySide6.QtCore import Qt

from core import lots
from core.i18n import tr
from core.roads import ground_key
from tools.base import Tool, ToolContext
from tools.road import _high, ground_under, local, world


class LotsTool(Tool):
    name = "Lots"
    description = ("Click inside a block closed by roads, or draw its "
                   "outline: it is divided into numbered lots. Type "
                   "front;depth first.")
    vcb_label = "Front;Depth"
    allow_inferences = False
    wireframe_color = (0.09, 0.36, 0.72, 1.0)
    front, deep = lots.NEW["front"], lots.NEW["deep"]

    def __init__(self) -> None:
        self._reset()

    def _reset(self) -> None:
        self.terrain = None
        self.points: list = []
        self._hover = None
        self._lines: list = []

    def on_activate(self, viewport) -> None:
        self._reset()

    def on_deactivate(self, viewport) -> None:
        self._reset()

    def on_cancel(self, viewport) -> None:
        self._reset()
        viewport.update()

    def status_clause(self) -> str:
        from core.units import fmt_len
        return tr("Front {front}, depth {deep}", front=fmt_len(self.front),
                  deep=fmt_len(self.deep))

    def rubber_band_lines(self):
        return self._lines

    def _show(self, terrain, ring) -> None:
        ground_key(terrain, works=True)
        points = [world(terrain, x, y, z + 0.05) for (x, y), z in
                  zip(ring, _high(terrain, ring))]
        self._lines = list(zip(points, points[1:] + points[:1]))

    def on_hover(self, ctx: ToolContext) -> None:
        self._lines = []
        terrain = self.terrain or ground_under(ctx.viewport, ctx.screen)
        if terrain is not None:
            at = local(terrain, ctx.world)
            if self.points:
                self._show(terrain, [*self.points, at])
            else:
                block = lots.enclosed(terrain, at)
                if block:
                    self._show(terrain, block)
        ctx.viewport.update()

    def on_click(self, ctx: ToolContext) -> None:
        viewport = ctx.viewport
        terrain = self.terrain or ground_under(viewport, ctx.screen)
        if terrain is None:
            viewport.flash_status(tr("Click on a terrain"))
            return
        at = local(terrain, ctx.world)
        if not self.points:
            block = lots.enclosed(terrain, at)
            if block:
                self._make(viewport, terrain, block)
                return
        elif len(self.points) > 2 and self._near_first(ctx):
            self._make(viewport, terrain, self.points)
            return
        self.terrain = terrain
        if not self.points or math.dist(at, self.points[-1]) > 0.05:
            self.points.append(at)

    def _near_first(self, ctx) -> bool:
        x, y = self.points[0]
        z, = _high(self.terrain, [(x, y)])
        p = ctx.viewport._world_to_pixel(world(self.terrain, x, y, z))
        return p is not None and math.hypot(
            p[0] - ctx.screen.x(), p[1] - ctx.screen.y()) < 12

    def on_key(self, viewport, key: int, modifiers) -> bool:
        if key in (Qt.Key_Return, Qt.Key_Enter) and self.points:
            if len(self.points) > 2:
                self._make(viewport, self.terrain, self.points)
            return True
        return super().on_key(viewport, key, modifiers)

    def on_value(self, viewport, value) -> bool:
        sizes = value if isinstance(value, tuple) else (value, self.deep)
        if len(sizes) != 2 or min(sizes) < 1:
            return False
        type(self).front, type(self).deep = map(float, sizes)
        self.refresh_hint(viewport)
        return True

    def _make(self, viewport, terrain, outline) -> None:
        command = lots.AddBlockCommand(terrain, outline, front=self.front,
                                       deep=self.deep)
        self._reset()
        if not viewport.history.execute(command):
            viewport.flash_status(viewport.history.last_rejected or "", 6000)
            return
        viewport.scene.select([command.group])
        window = viewport.window()
        if hasattr(window, "show_road"):
            window.show_road(None, 3)
        viewport.update()
