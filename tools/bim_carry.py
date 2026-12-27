# SPDX-License-Identifier: GPL-3.0-or-later
"""A column, a footing, a component or an opening taken by hand to another
place: dragged with Select, or picked up and put down with Move. A column
finds its place on the walls as when it is put (core/bim_fit.py)."""
from __future__ import annotations

import numpy as np
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPen, QPolygonF, QVector3D

from core import bim_fit, bim_link
from core.bim_link import BimCommand, number
from core.i18n import tr
from tools.move import MoveTool

#: What is carried by itself; walls, slabs and pipes are moved with Move.
CARRIED = ("column", "foundation", "pile", "component", "door", "window",
           "niche", "wallopening")
#: A press that moves less than this (pixels) is a click.
CLICK = 5


def under(viewport, x: float, y: float) -> str | None:
    """The element of :data:`CARRIED` at a pixel, in the model or in the
    drawing that is open."""
    link = viewport.scene.bim
    if link is None or not link.awake or viewport.scene.edit_group:
        return None
    group = viewport.pick_group(x, y)
    i = bim_link.element_id(group) if group is not None else None
    if (i is None or link.row(i)["category"] not in CARRIED) and getattr(
            viewport, "drawing_view", None) is not None:
        n = viewport.element_under(x, y)
        i = link.id_of(n) if n is not None else None
    if i not in link.shown or link.row(i)["category"] not in CARRIED or (
            link.shown[i].group.hidden or link.params(i)["pinned"]):
        return None
    return i


class Carry:
    def __init__(self, viewport, i: str, ctx) -> None:
        self.i, self._viewport = i, viewport
        link = viewport.scene.bim
        self.pressed = ctx.screen.x(), ctx.screen.y()
        points = link.shown[i].points
        self._z = float(points[:, 2].min())
        self._top = float(points[:, 2].max())
        self._grab = self._ground(ctx)
        known = link.params(i)["params"]
        self._column = link.row(i)["category"] == "column"
        low, high = points[:, :2].min(0), points[:, :2].max(0)
        self._from = np.array(known["position"][:2] if known.get("position")
                              else (low + high) / 2)
        self._angle = float(known.get("rotation_deg") or 0.0)
        self._ring = self._foot(points)
        self._lines = bim_fit.lines(link, self._z) if self._column else []
        self._size = bim_fit.size_of(link, link.row(i)["type"])
        self.fit, self._to, self.moved = None, self._from, False

    def _foot(self, points) -> np.ndarray:
        from shapely import MultiPoint
        hull = MultiPoint(points[:, :2]).convex_hull
        return np.array(hull.exterior.coords[:-1]) if hasattr(
            hull, "exterior") else points[:1, :2]

    def _ground(self, ctx) -> np.ndarray:
        """The cursor on the plane the element stands on."""
        view = self._viewport
        at = view._ray_plane(*view._pixel_to_ray(
            ctx.screen.x(), ctx.screen.y()), QVector3D(0, 0, self._z),
            QVector3D(0, 0, 1))
        at = at if at is not None else ctx.world
        return np.array((at.x(), at.y()))

    def hover(self, ctx) -> None:
        if not self.moved and max(
                abs(ctx.screen.x() - self.pressed[0]),
                abs(ctx.screen.y() - self.pressed[1])) < CLICK:
            return
        self.moved = True
        # Where its middle would be; on a wall, where the cursor is says it.
        self._to = self._from + self._ground(ctx) - self._grab
        self.fit = bim_fit.fit(
            self._lines, self._to, self._size,
            self._own_turn()) if self._column else None
        if self.fit is not None:
            self._to = np.array(self.fit.at)

    def _own_turn(self) -> float:
        """Its turn over that of the wall it is on: a column put crosswise
        stays so."""
        near = bim_fit.fit(self._lines, self._from, self._size)
        turn = self._angle - (near.angle if near is not None else 0.0)
        return float(round(turn / 90) * 90 % 360) if near is not None else (
            self._angle)

    def typed(self, metres: float) -> bool:
        there = (bim_fit.at_distance(self.fit, metres)
                 if self.fit is not None else None)
        if there is None:
            return False
        self.fit, self._to, self.moved = there, np.array(there.at), True
        return True

    def command(self) -> BimCommand | None:
        shift = self._to - self._from
        turn = self.fit.angle if self.fit is not None else self._angle
        if not self.moved or (np.hypot(*shift) < 1e-4
                              and abs(turn - self._angle) < 1e-3):
            return None
        n = number(self.i)
        if self._column:
            params = {"position": self._to.round(5).tolist(),
                      "rotation_deg": round(turn, 4)}
            return BimCommand(lambda link, _scene: link.run(
                "element_set", id=n, params=params) and None)
        delta = shift.round(5).tolist()
        return BimCommand(lambda link, _scene: link.run(
            "elements_move", ids=[n], delta=delta) and None)

    def finish(self) -> bool:
        """Put it there; whether it was."""
        command = self.command()
        view = self._viewport
        if command is None or not view.window().run_bim(command):
            return False
        link = view.scene.bim
        if self.i in link.shown:
            view.scene.selection.clear()
            view.scene.selection.add(link.shown[self.i].group)
            view.notify_scene_changed()
        return True

    def paint(self, viewport, painter) -> None:
        if not self.moved:
            return
        from tools.bim_place import draw_gaps
        from views.theme import accent_color
        turn = np.radians((self.fit.angle if self.fit is not None
                           else self._angle) - self._angle)
        spin = np.array(((np.cos(turn), -np.sin(turn)),
                         (np.sin(turn), np.cos(turn))))
        ring = (self._ring - self._from) @ spin.T + self._to
        pixels, tops = ([viewport._world_to_pixel(QVector3D(*p, z))
                         for p in ring] for z in (self._z, self._top))
        if all(p is not None for p in (*pixels, *tops)):
            painter.save()
            fill = QColor(accent_color())
            fill.setAlpha(70)
            painter.setPen(QPen(accent_color(), 2, Qt.SolidLine))
            painter.setBrush(fill)
            for face in (pixels, tops):
                painter.drawPolygon(QPolygonF([QPointF(*p) for p in face]))
            for p, q in zip(pixels, tops):
                painter.drawLine(QPointF(*p), QPointF(*q))
            painter.restore()
        if self.fit is not None:
            draw_gaps(viewport, painter, self.fit, self._z)


class MoveElementTool(MoveTool):
    """Move as the window has it: a click takes a column or an opening up,
    another puts it down."""

    _carry: Carry | None = None

    def on_click(self, ctx) -> None:
        viewport = ctx.viewport
        if self._carry is not None:
            self._carry.hover(ctx)
            self._carry.finish()
            self._carry = None
            viewport.update()
            return
        if self.grab is None and not ctx.modifiers & (
                Qt.ControlModifier | Qt.ShiftModifier) and not self._copy:
            i = under(viewport, ctx.screen.x(), ctx.screen.y())
            alone = {bim_link.element_id(g) for g
                     in viewport.scene.selection} <= {i}
            if i is not None and alone:
                self._carry = Carry(viewport, i, ctx)
                viewport.flash_status(tr(
                    "Click where it goes, or type how far from the corner"))
                return
        super().on_click(ctx)

    def on_hover(self, ctx) -> None:
        if self._carry is None:
            super().on_hover(ctx)
            return
        self._carry.hover(ctx)
        ctx.viewport.update()

    def on_value(self, viewport, value) -> bool:
        if self._carry is None:
            return super().on_value(viewport, value)
        if isinstance(value, tuple) or not self._carry.typed(float(value)):
            return False
        self._carry.finish()
        self._carry = None
        return True

    def on_cancel(self, viewport) -> None:
        if self._carry is not None:
            self._carry = None
            viewport.update()
            return
        super().on_cancel(viewport)

    def on_deactivate(self, viewport) -> None:
        self._carry = None
        super().on_deactivate(viewport)

    def draw_overlay(self, viewport, painter) -> None:
        if self._carry is not None:
            self._carry.paint(viewport, painter)
        else:
            super().draw_overlay(viewport, painter)
