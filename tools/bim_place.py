# SPDX-License-Identifier: GPL-3.0-or-later
"""The tool that places what core/bim_place.py lists: it takes the points its
gesture asks for, with the fields of its line."""
from __future__ import annotations

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QVector3D
from PySide6.QtWidgets import QInputDialog

from core import bim_fit, bim_link, bim_place, bim_types
from core.i18n import tr
from core.units import fmt_len
from tools.bim import _InWallTool, _Maker, _near, _ring, level_z


def draw_gaps(viewport, painter, fitted, z: float) -> None:
    """How far the column is from each end of its wall, written on the
    wall."""
    from PySide6.QtCore import QPointF, QRectF, Qt
    from PySide6.QtGui import QColor, QPen
    from views.theme import accent_color
    painter.save()
    for a, b, size in fitted.gaps():
        one, two = (viewport._world_to_pixel(QVector3D(*p, z))
                    for p in (a, b))
        if one is None or two is None:
            continue
        painter.setPen(QPen(accent_color(), 1.5, Qt.DashLine))
        painter.drawLine(QPointF(*one), QPointF(*two))
        text = fmt_len(size)
        wide = painter.fontMetrics().horizontalAdvance(text) + 12
        box = QRectF((one[0] + two[0] - wide) / 2,
                     (one[1] + two[1]) / 2 - 10, wide, 20)
        painter.setPen(Qt.NoPen)
        painter.setBrush(accent_color())
        painter.drawRoundedRect(box, 4, 4)
        painter.setPen(QColor(255, 255, 255))
        painter.drawText(box, Qt.AlignCenter, text)
    painter.restore()


class PlaceTool(_Maker):
    #: The level's height under the cursor.
    _z = 0.0

    def __init__(self, key: str, name: str, description: str) -> None:
        super().__init__()
        self.key, self.name, self.description = key, name, description
        self.what = bim_place.PLACES[key]
        self.options = self.what.fields
        #: The fields of the line, as they are.
        self.values = {o.key: o.default for o in self.options}
        self.angle = 0.0
        self.points: list = []
        #: The place a wall or a grid line gives it (core/bim_fit.py), and
        #: those lines while nothing changes.
        self._fit = None
        self._lines_at: tuple = (None, ([], []))

    @property
    def category(self) -> str:
        return bim_place.category_of(self.what, self.values)

    def on_activate(self, viewport) -> None:
        super().on_activate(viewport)
        self.points = []
        self.work_plane = None

    def on_cancel(self, viewport) -> None:
        self.on_activate(viewport)
        viewport.update()

    on_deactivate = on_cancel

    def on_undo(self, viewport) -> bool:
        if not self.points:
            return False
        self.points.pop()
        self._lines = []
        viewport.update()
        return True

    # ---- the points -------------------------------------------------------------
    def _at(self, ctx) -> QVector3D:
        if self.what.drawn:
            return QVector3D(ctx.world)
        scene = ctx.viewport.scene
        z = (self.points[0].z() if self.points
             else self._level_z(scene, self._foot_of(ctx)))
        x, y = ctx.world.x(), ctx.world.y()
        self._fit = self._fitted(scene, (x, y), z)
        if self._fit is not None:
            x, y = self._fit.at
        return QVector3D(x, y, z)

    def _foot_of(self, ctx) -> float:
        """Where what is under the cursor stands: a column put on the top or
        the side of a wall goes from the level of that wall, not on it."""
        viewport = ctx.viewport
        link = viewport.scene.bim
        if (self.what.rises or self.what.fits) and link is not None and (
                link.awake):
            group = viewport.pick_group(ctx.screen.x(), ctx.screen.y())
            i = bim_link.element_id(group) if group is not None else None
            if i in link.shown and link.row(i)["category"] in (
                    "wall", "column", "beam"):
                return float(link.shown[i].points[:, 2].min()) + 1e-3
        return ctx.world.z()

    def _level_z(self, scene, z: float) -> float:
        """The height of the level it goes on: the one chosen, else the
        view's."""
        there = bim_place.level_of(scene, self.values.get("level"))
        return level_z(scene, z) if there is None else there

    def _fitted(self, scene, at, z: float):
        link = scene.bim
        if not self.what.fits or self.values.get("fit") == "free" or (
                link is None or not link.awake):
            return None
        now = (id(link), link.project["revision"], scene.version, z)
        if self._lines_at[0] != now:
            self._lines_at = now, (bim_fit.lines(link, z),
                                   bim_fit.below(link, z))
        known, over = self._lines_at[1]
        return bim_fit.fit(known, at, bim_fit.size_of(
            link, bim_types.next_type(link, self.category)), self.angle,
            mode=self.values.get("fit") or "auto", over=over)

    def on_value(self, viewport, value) -> bool:
        """A distance typed: from the corner to the column's face."""
        if self._fit is None or isinstance(value, tuple):
            return False
        there = bim_fit.at_distance(self._fit, float(value))
        if there is None:
            return False
        self._fit = there
        return self._place(viewport, [QVector3D(
            *there.at, self._level_z(viewport.scene, self._z))])

    @property
    def vcb_label(self):
        return "From the corner" if self.what.fits else None

    def draw_overlay(self, viewport, painter) -> None:
        if self._fit is not None and not self.points:
            draw_gaps(viewport, painter, self._fit, self._z)

    def on_click(self, ctx) -> None:
        viewport, gesture = ctx.viewport, self.what.gesture
        if self.what.drawn and viewport.drawing() is None:
            viewport.flash_status(tr(
                "Open a plan, an elevation or a section first"))
            return
        if gesture == "host":
            host = self._host(ctx)
            if host is None:
                viewport.flash_status(
                    tr("Click a wall") if self.what.host == "wall"
                    else tr("Click a pipe"))
                return
            self._place(viewport, [self._at(ctx)], host)
            return
        at = self._at(ctx)
        if gesture == "point":
            self._place(viewport, [at])
            return
        closing = len(self.points) > 2 and _near(viewport, at,
                                                 self.points[0])
        if gesture in ("path", "outline") and closing:
            if gesture == "path" and "closed" in self.values:
                self.values["closed"] = True
            self._place(viewport, self.points)
            return
        self.points.append(at)
        if not self.what.drawn:
            self.work_plane = (at, QVector3D(0, 0, 1))
        if gesture == "measure" and len(self.points) == (
                2 if self.values["kind"] in ("radial", "diameter") else 3):
            self._place(viewport, self.points)
        elif gesture == "three" and len(self.points) == 3:
            self._place(viewport, self.points)
        elif gesture in ("line", "chain", "way") and len(self.points) == 2:
            if self._place(viewport, self.points) and gesture == "chain":
                self.points = [at]        # the next one goes on from there
        self._show(None)

    def on_double_click(self, ctx) -> None:
        self._close(ctx.viewport)

    def on_key(self, viewport, key: int, modifiers) -> bool:
        if key in (Qt.Key_Return, Qt.Key_Enter) and self.points:
            self._close(viewport)
            return True
        if self.what.turns and key in (Qt.Key_Left, Qt.Key_Right):
            self.angle = (self.angle + (90 if key == Qt.Key_Left
                                        else -90)) % 360
            return True
        return super().on_key(viewport, key, modifiers)

    def _close(self, viewport) -> None:
        """The path ends here, or the outline goes back to its first
        point."""
        least = {"path": 2, "outline": 3}.get(self.what.gesture)
        if least is not None and len(self.points) >= least:
            self._place(viewport, self.points)
        else:
            self.on_cancel(viewport)

    def _place(self, viewport, points, host=None) -> bool:
        flat = [(p.x(), p.y()) for p in points]
        z, view, values = points[0].z(), None, self.values
        self.points, self._lines = [], []
        if self.what.drawn:
            view = viewport.drawing_view
            _drawing, frame, _scale = viewport.drawing()
            flat = [tuple(float((np.array(p.toTuple()) - frame["origin"])
                                @ frame[side]) for side in ("right", "up"))
                    for p in points]
        if self.key == "note":
            text, ok = QInputDialog.getMultiLineText(
                viewport.window(), tr("Note in the Drawing"), tr("Text"))
            if not ok or not text.strip():
                return False
            values = {**values, "text": text.strip()}
        return self.make(viewport, bim_place.place(
            self.what, flat, z, values, angle=self._fit.angle
            if self._fit is not None else self.angle, host=host,
            view=view))

    def _host(self, ctx):
        """The wall or the pipe under the cursor."""
        if self.what.host == "wall":
            return _InWallTool._under(self, ctx)
        link = ctx.viewport.scene.bim
        if link is None or not link.awake:
            return None
        at = np.array((ctx.world.x(), ctx.world.y()))
        best, found = 0.5, None
        for i in link.shown:
            if link.row(i)["category"] != self.what.host:
                continue
            params = link.params(i)["params"]
            a = np.array(params["start"][:2])
            way = np.array(params["end"][:2]) - a
            t = np.clip((at - a) @ way / max(way @ way, 1e-9), 0.0, 1.0)
            off = float(np.hypot(*(a + way * t - at)))
            if off < best:
                best, found = off, i
        return found

    # ---- what it shows ----------------------------------------------------------
    def on_hover(self, ctx) -> None:
        at = self._at(ctx)
        self._z = at.z()
        self._show(at, ctx.viewport.scene.bim)
        ctx.viewport.update()

    def _show(self, hover, link=None) -> None:
        points = [*self.points, *([hover] if hover is not None else [])]
        if self.what.gesture in ("point", "host"):
            self._lines = (self._footprint(points[-1], link)
                           if points and not self.what.drawn else [])
        elif self.key in ("callout", "platform") and len(points) == 2:
            a, b = points
            self._lines = _ring([a, QVector3D(b.x(), a.y(), a.z()), b,
                                 QVector3D(a.x(), b.y(), b.z())])
        elif self.what.gesture == "outline" and len(points) > 2:
            self._lines = _ring(points)
        else:
            self._lines = list(zip(points, points[1:]))

    def _footprint(self, at, link) -> list:
        w, d = (bim_fit.size_of(link, bim_types.next_type(
            link, self.category)) if self.what.fits and link is not None
            and link.awake else self._size(link))
        turn = np.radians(self._fit.angle if self._fit is not None
                          else self.angle)
        c, s = np.cos(turn), np.sin(turn)
        foot = [QVector3D(at.x() + x * w / 2 * c - y * d / 2 * s,
                          at.y() + x * w / 2 * s + y * d / 2 * c, at.z())
                for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        if not self.what.fits or link is None or not link.awake:
            return _ring(foot)
        up = QVector3D(0, 0, self._tall(link, at.z()))
        top = [p + up for p in foot]
        return [*_ring(foot), *_ring(top), *zip(foot, top)]

    def _tall(self, link, z: float) -> float:
        """How high it will be."""
        if self.values.get("height"):
            return self.values["height"]
        above = [lv for lv in link.levels() if lv["z"] > z + 0.01]
        chosen = next((lv["z"] for lv in above
                       if lv["id"] == self.values.get("top_level")), None)
        high = [lv["z"] for lv in above
                if lv["z"] >= z + bim_link.LEAST_STOREY]
        return (chosen if chosen is not None else min(
            high, default=z + 3.0)) - z

    def _size(self, link) -> tuple:
        """The sides of the next one, as its type says them."""
        kind = (bim_types.next_type(link, self.category)
                if link is not None and link.awake and self.category
                else None)
        if kind is None:
            return (0.2, 0.2)
        params = bim_types.read(link, kind)["params"]
        for size in (*(params.get("section") or {}).values(), params):
            wide = size.get("width") or size.get("diameter")
            if isinstance(wide, float):
                return (wide, size.get("depth") or size.get("length") or wide)
        sizes = {p["name"]: p["value"] for p in (
            params.get("def") or {}).get("params", ())
            if p.get("kind") == "Length"}
        big = [v for v in sizes.values() if v > 0.02][:2]
        return tuple(big) if len(big) == 2 else (0.2, 0.2)
