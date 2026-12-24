# SPDX-License-Identifier: GPL-3.0-or-later
"""Draw ▸ Wall: walls of the BIM engine (core/bim_link.py), drawn as the
Line is — point by point, a length typed, Ctrl+Z back one — on a level, up
to the next one."""
from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtGui import QVector3D
from PySide6.QtWidgets import QApplication

from core import bim_link, levels
from core.i18n import tr
from tools.line import LineTool


class WallTool(LineTool):
    name = "Wall"
    shortcut = None
    description = ("Draw walls point by point on a level, in layers and up "
                   "to the next level.")

    def on_activate(self, viewport) -> None:
        super().on_activate(viewport)
        bim_link.of(viewport.scene).warm()

    @staticmethod
    def level_at(scene, z: float) -> float:
        """The height of the level a wall drawn at ``z`` stands on: the open
        floor plan's, else the highest not above the point."""
        if scene.plan_cut is not None:
            return scene.plan_cut.level
        heights = [lv["z"] for lv in levels.levels_of(scene)]
        return next((h for h in heights if h <= z + bim_link.SAME),
                    heights[-1] if heights else 0.0)

    def on_click(self, ctx) -> None:
        viewport = ctx.viewport
        z = (self.level_at(viewport.scene, ctx.world.z())
             if self.start_point is None else self.start_point.z())
        point = QVector3D(ctx.world.x(), ctx.world.y(), z)
        if self.start_point is None:
            self.work_plane = (point, QVector3D(0, 0, 1))
        self._waiting(viewport, lambda: super(WallTool, self).on_click(
            replace(ctx, world=point)))

    def on_hover(self, ctx) -> None:
        if self.start_point is not None:
            ctx = replace(ctx, world=QVector3D(
                ctx.world.x(), ctx.world.y(), self.start_point.z()))
        super().on_hover(ctx)

    def on_value(self, viewport, value) -> bool:
        return self._waiting(viewport, lambda: super(WallTool, self).on_value(
            viewport, value))

    def _waiting(self, viewport, act):
        """``act`` under the hourglass; a wall the engine refused ends the
        chain and says why."""
        viewport.history.last_rejected = None
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            out = act()
        finally:
            QApplication.restoreOverrideCursor()
        reason = viewport.history.last_rejected
        if reason:
            self._reset()
            viewport.flash_status(reason)
        return out

    def _commit_edge(self, _viewport, start, end):
        return bim_link.add_wall((start.x(), start.y()), (end.x(), end.y()),
                                 start.z())

    def rubber_band_lines(self):
        """The wall's footprint."""
        if self.start_point is None or self.hover_point is None:
            return []
        a, b = self.start_point, self.hover_point
        side = QVector3D.crossProduct(QVector3D(0, 0, 1),
                                      (b - a).normalized())
        side *= sum(t for _n, _c, t in bim_link.WALL_LAYERS) / 2
        ring = [a - side, b - side, b + side, a + side]
        return list(zip(ring, ring[1:] + ring[:1]))
