# SPDX-License-Identifier: GPL-3.0-or-later
"""Topography ▸ Ramp: click where it starts and where it ends; it goes from
the one height to the other, as wide as the number typed, and is laid in the
terrain with its slopes — a platform that rises."""
from __future__ import annotations

import math

from PySide6.QtGui import QVector3D

from core import terrain_platform as tp
from core.i18n import tr
from tools.base import Tool, ToolContext
from tools.road import ground_under, world

#: The slopes a ramp is given at its sides, in percent.
SIDES = 100.0


class RampTool(Tool):
    name = "Ramp"
    description = ("Click where the ramp starts and where it ends: it rises "
                   "from the one to the other. Type its width.")
    vcb_label = "Width"
    allow_inferences = False
    wireframe_color = (0.09, 0.36, 0.72, 1.0)
    wide = 3.0

    def __init__(self) -> None:
        self._reset()

    def _reset(self) -> None:
        self.terrain = self.start_point = self._hover = None

    def on_activate(self, viewport) -> None:
        self._reset()

    def on_deactivate(self, viewport) -> None:
        self._reset()

    def on_cancel(self, viewport) -> None:
        self._reset()
        viewport.update()

    def status_clause(self) -> str:
        from core.units import fmt_len
        return tr("Width {size}", size=fmt_len(self.wide))

    def _corners(self) -> list | None:
        """The four corners in the terrain's space, from start to end."""
        if self.start_point is None or self._hover is None:
            return None
        inv = (self.terrain.xform.inverted()[0]
               if self.terrain.xform is not None else None)
        a, b = (p if inv is None else inv.map(p)
                for p in (self.start_point, self._hover))
        long = math.hypot(b.x() - a.x(), b.y() - a.y())
        if long < 0.3:
            return None
        nx, ny = ((b.y() - a.y()) / long * self.wide / 2,
                  -(b.x() - a.x()) / long * self.wide / 2)
        return [(a.x() + nx, a.y() + ny, a.z()),
                (b.x() + nx, b.y() + ny, b.z()),
                (b.x() - nx, b.y() - ny, b.z()),
                (a.x() - nx, a.y() - ny, a.z())]

    def on_hover(self, ctx: ToolContext) -> None:
        self._hover = QVector3D(ctx.world)
        ctx.viewport.update()

    def on_click(self, ctx: ToolContext) -> None:
        if self.terrain is None:
            self.terrain = ground_under(ctx.viewport, ctx.screen)
            if self.terrain is None:
                ctx.viewport.flash_status(tr("Click on a terrain"))
                return
            self.start_point = QVector3D(ctx.world)
            return
        self._hover = QVector3D(ctx.world)
        corners = self._corners()
        if corners is None:
            return
        a, b = corners[0], corners[1]
        long = math.dist(a[:2], b[:2])
        command = tp.AddPlatformCommand(
            self.terrain, [c[:2] for c in corners], (a[2] + b[2]) / 2,
            SIDES, tilt=((b[2] - a[2]) / long, math.degrees(math.atan2(
                b[1] - a[1], b[0] - a[0]))))
        self._reset()
        if ctx.viewport.history.execute(command):
            ctx.viewport.scene.select([command.group])
        ctx.viewport.update()

    def on_value(self, viewport, value) -> bool:
        if isinstance(value, tuple) or value < 0.3:
            return False
        type(self).wide = float(value)
        self.refresh_hint(viewport)
        viewport.update()
        return True

    def value_label(self):
        corners = self._corners()
        if corners is None:
            return None
        from core.units import localized
        a, b = corners[0], corners[1]
        return (localized(f"{(b[2] - a[2]) / math.dist(a[:2], b[:2]) * 100:.1f} %"),
                self._hover)

    def rubber_band_lines(self):
        corners = self._corners()
        if corners is None:
            return []
        ring = [world(self.terrain, x, y, z + 0.05) for x, y, z in corners]
        return list(zip(ring, ring[1:] + ring[:1]))


