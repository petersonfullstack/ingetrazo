# SPDX-License-Identifier: GPL-3.0-or-later
"""Architecture ▸ Wall: walls of the BIM engine (core/bim_link.py), drawn as the
Line is — point by point, a length typed, Ctrl+Z back one — on a level, up
to the next one."""
from __future__ import annotations

from dataclasses import replace

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QVector3D
from PySide6.QtWidgets import QApplication

from core import bim_link, bim_walls, levels
from core.i18n import tr
from core.wall_trace import trace
from tools.base import Tool
from tools.line import LineTool


class WallTool(LineTool):
    name = "Wall"
    shortcut = None
    description = ("Draw walls point by point on a level, in layers and up "
                   "to the next level.")

    def on_activate(self, viewport) -> None:
        super().on_activate(viewport)
        bim_link.of(viewport.scene).warm()
        self._thickness = bim_walls.current_thickness(viewport.scene)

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
        return bim_walls.add_wall((start.x(), start.y()), (end.x(), end.y()),
                                  start.z())

    def rubber_band_lines(self):
        """The wall's footprint."""
        if self.start_point is None or self.hover_point is None:
            return []
        a, b = self.start_point, self.hover_point
        side = QVector3D.crossProduct(QVector3D(0, 0, 1),
                                      (b - a).normalized())
        side *= self._thickness / 2
        ring = [a - side, b - side, b + side, a + side]
        return list(zip(ring, ring[1:] + ring[:1]))


class SplitWallTool(Tool):
    """Architecture ▸ Split Wall: a click on a wall makes two of it, each
    with its own type from then on."""

    name = "Split Wall"
    description = "Divide a wall in two at the point you click."

    def __init__(self) -> None:
        self._cut: list = []

    def on_activate(self, viewport) -> None:
        self._cut = []

    on_deactivate = on_cancel = on_activate

    @staticmethod
    def _under(ctx):
        """``(wall id, axis start, axis end, point)`` under the cursor."""
        viewport = ctx.viewport
        group = viewport.pick_group(ctx.screen.x(), ctx.screen.y())
        wall = bim_link.element_id(group) if group is not None else None
        link = viewport.scene.bim
        if wall is None or link is None or wall not in link.shown:
            return None
        if not link.awake and link.asleep():
            return None
        a, b = bim_walls.axis_of(link, wall)
        point = np.array((ctx.world.x(), ctx.world.y()))
        t = np.clip((point - a) @ (b - a) / ((b - a) @ (b - a)), 0.0, 1.0)
        return wall, a, b, a + (b - a) * t

    def on_hover(self, ctx) -> None:
        found, self._cut = self._under(ctx), []
        if found:
            wall, a, b, at = found
            link = ctx.viewport.scene.bim
            way = (b - a) / np.linalg.norm(b - a)
            z = link.shown[wall].points[:, 2]
            half = bim_walls.thickness_of(
                bim_walls.type_of(link, wall)) / 2 + 0.01
            side = np.array((-way[1], way[0])) * half
            ring = [QVector3D(*p, h) for p, h in (
                (at - side, z.min()), (at + side, z.min()),
                (at + side, z.max()), (at - side, z.max()))]
            self._cut = list(zip(ring, ring[1:] + ring[:1]))
        ctx.viewport.update()

    def on_click(self, ctx) -> None:
        viewport, found = ctx.viewport, self._under(ctx)
        if found is None:
            viewport.flash_status(tr("Click a wall"))
            return
        wall, _a, _b, at = found
        history = viewport.history
        command = bim_walls.split(viewport.scene.bim, wall, at)
        if history.execute(command):
            self._cut = []
            viewport.scene.selection.clear()
            viewport.scene.selection.update(
                viewport.scene.bim.shown[i].group
                for i in command.result["ids"])
            viewport.notify_scene_changed()
        else:
            viewport.flash_status(history.last_rejected or history.last_error)

    def rubber_band_lines(self):
        return self._cut


class ConvertWallTool(Tool):
    """Architecture ▸ Turn into Walls: finds the straight walls of the
    selected blocks (or of the one clicked) and shows them on the model and
    in a list to look over (views/wall_panel.py)."""

    name = "Turn into Walls"
    description = ("Put layered walls, with their openings, in the place of "
                   "modelled blocks.")
    uses_snap = False

    def __init__(self) -> None:
        self._lines: list = []
        self._dialog = None

    def on_activate(self, viewport) -> None:
        from core.group import Group
        self._start(viewport, [g for g in viewport.scene.selection
                               if isinstance(g, Group)])

    def on_deactivate(self, viewport) -> None:
        self._lines = []
        dialog, self._dialog = self._dialog, None
        if dialog is not None:
            dialog.reject()

    def on_cancel(self, viewport) -> None:
        if self._dialog is not None:
            self._dialog.reject()

    def on_click(self, ctx) -> None:
        if self._dialog is None:
            group = ctx.viewport.pick_group(ctx.screen.x(), ctx.screen.y())
            self._start(ctx.viewport, [group] if group is not None else [])

    def _start(self, viewport, groups) -> None:
        if not groups:
            return
        found = []
        for group, matrix in bim_walls.blocks_in(groups):
            out = trace(bim_walls.faces_of(group.mesh, matrix))
            if out.walls:
                found.append((group, matrix, out))
        if not found:
            viewport.flash_status(tr(
                "No straight walls found in what is selected"))
            return
        bim_link.of(viewport.scene).warm()
        viewport.scene.selection.clear()
        from views.wall_panel import ConvertDialog
        self._dialog = ConvertDialog(viewport.window(), found)
        self._dialog.finished.connect(
            lambda result: self._done(viewport, result))
        self._dialog.show()

    def _done(self, viewport, result) -> None:
        dialog, self._dialog = self._dialog, None
        self._lines = []
        if dialog is None:                 # the tool was left
            return
        window = viewport.window()
        if result:
            command = dialog.command()
            if window.tray.walls.run(command):
                viewport.scene.selection.clear()
                viewport.scene.selection.update(
                    viewport.scene.bim.shown[i].group
                    for i in command.commands[0].result)
                viewport.notify_scene_changed()
        dialog.deleteLater()
        window._activate_tool("select")

    def show(self, viewport, walls, lit=()) -> None:
        """Draw the outline of ``walls`` over the model, with a cross on
        those of ``lit``."""
        self._lines = []
        for wall in walls:
            u, n = wall.along, np.array((-wall.along[1], wall.along[0]))
            half = n * wall.thickness / 2
            low, high = ([QVector3D(*p, z) for p in (
                wall.a - half, wall.b - half, wall.b + half, wall.a + half)]
                for z in (wall.base, wall.top))
            for ring in (low, high):
                self._lines += zip(ring, ring[1:] + ring[:1])
            self._lines += zip(low, high)
            if wall in lit:
                self._lines += [(low[0], high[1]), (low[1], high[0]),
                                (low[3], high[2]), (low[2], high[3])]
            for middle, sill, width, height in wall.openings:
                at = [wall.a + u * (middle + s * width / 2) for s in (-1, 1)]
                for side in (-half, half):
                    ring = [QVector3D(*(at[k] + side),
                                      wall.base + sill + h)
                            for k, h in ((0, 0), (1, 0), (1, height),
                                         (0, height))]
                    self._lines += zip(ring, ring[1:] + ring[:1])
        viewport.update()

    def rubber_band_lines(self):
        return self._lines
