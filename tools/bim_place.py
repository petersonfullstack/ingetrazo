# SPDX-License-Identifier: GPL-3.0-or-later
"""The tool that places what core/bim_place.py lists: it takes the points its
gesture asks for, with the fields of its line."""
from __future__ import annotations

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QVector3D
from PySide6.QtWidgets import QInputDialog

from core import bim_link, bim_place, bim_types
from core.i18n import tr
from tools.bim import _InWallTool, _Maker, _near, _ring, level_z


class PlaceTool(_Maker):
    def __init__(self, key: str, name: str, description: str) -> None:
        super().__init__()
        self.key, self.name, self.description = key, name, description
        self.what = bim_place.PLACES[key]
        self.options = self.what.options
        #: The fields of the line, as they are.
        self.values = {o.key: o.default for o in self.options}
        self.angle = 0.0
        self.points: list = []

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
        z = (self.points[0].z() if self.points
             else level_z(ctx.viewport.scene, ctx.world.z()))
        return QVector3D(ctx.world.x(), ctx.world.y(), z)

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
            self.what, flat, z, values, angle=self.angle, host=host,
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
        self._show(self._at(ctx), ctx.viewport.scene.bim)
        ctx.viewport.update()

    def _show(self, hover, link=None) -> None:
        points = [*self.points, *([hover] if hover is not None else [])]
        if self.what.gesture in ("point", "host"):
            self._lines = (self._footprint(points[-1], link)
                           if points and not self.what.drawn else [])
        elif self.key == "callout" and len(points) == 2:
            a, b = points
            self._lines = _ring([a, QVector3D(b.x(), a.y(), a.z()), b,
                                 QVector3D(a.x(), b.y(), b.z())])
        elif self.what.gesture == "outline" and len(points) > 2:
            self._lines = _ring(points)
        else:
            self._lines = list(zip(points, points[1:]))

    def _footprint(self, at, link) -> list:
        w, d = self._size(link)
        c, s = np.cos(np.radians(self.angle)), np.sin(np.radians(self.angle))
        return _ring([QVector3D(at.x() + x * w / 2 * c - y * d / 2 * s,
                                at.y() + x * w / 2 * s + y * d / 2 * c,
                                at.z())
                      for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))])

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
