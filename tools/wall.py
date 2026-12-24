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

    def on_click(self, ctx) -> None:
        scene = ctx.viewport.scene
        if self.start_point is not None:
            z = self.start_point.z()
        elif scene.plan_cut is not None:
            z = scene.plan_cut.level
        else:
            z = levels.under(scene, ctx.world.z())
        point = QVector3D(ctx.world.x(), ctx.world.y(), z)
        if self.start_point is None:
            self.work_plane = (point, QVector3D(0, 0, 1))
        self._waiting(ctx.viewport, lambda: super(WallTool, self).on_click(
            replace(ctx, world=point)))
        self._level_hover()

    def on_hover(self, ctx) -> None:
        super().on_hover(ctx)
        self._level_hover()

    def _level_hover(self) -> None:
        """The wall being drawn stays on its level, wherever the cursor
        is."""
        if self.start_point is not None and self.hover_point is not None:
            self.hover_point = QVector3D(self.hover_point.x(),
                                         self.hover_point.y(),
                                         self.start_point.z())

    def on_value(self, viewport, value) -> bool:
        if isinstance(value, tuple) and len(value) == 3:
            value = (*value[:2], 0.0)
        return self._waiting(viewport, lambda: super(WallTool, self).on_value(
            viewport, value))

    def _waiting(self, viewport, act):
        """``act`` under the hourglass; a wall that could not be made ends
        the chain and says why."""
        history = viewport.history
        history.last_rejected = history.last_error = None
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            out = act()
        finally:
            QApplication.restoreOverrideCursor()
        reason = history.last_rejected or history.last_error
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
