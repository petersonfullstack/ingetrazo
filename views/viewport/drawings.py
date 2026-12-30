# SPDX-License-Identifier: GPL-3.0-or-later
"""The BIM engine's drawings in the 3D view: a floor plan, an elevation or a
section of the navigator is drawn as on paper, over what was modelled freely,
and the tools go on working in it. A drawing without a place in the model — a
sheet, a legend, a detail — fills the view alone (views/paper_view.py)."""
from __future__ import annotations

import logging

import numpy as np
from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QVector3D

log = logging.getLogger("ingetrazo.bim")

#: The width of a pixel on a screen at 96 dots an inch (millimetres).
PIXEL = 25.4 / 96
#: What does not pass a check of the structure.
FAILED = QColor("#d64545")


class DrawingsMixin:
    #: The engine's view drawn here (its number), None in a free view.
    drawing_view: int | None = None

    def open_drawing(self, view: int | None) -> None:
        self.drawing_view = view
        self._drawing_kept = None
        self.update()

    def drawing(self):
        """``(the drawing, its frame, its scale)`` of the view open here, as
        the project is now; None in a free view or when it cannot be had."""
        view, link = self.drawing_view, self.scene.bim
        if view is None or link is None or not link.awake:
            return None
        key = (id(link), link.project["revision"], view)
        kept = getattr(self, "_drawing_kept", None)
        if kept is None or kept[0] != key:
            from core.bim_engine import EngineError, EngineRefused
            from views.drawing_paint import Drawing
            try:
                answer = link.ask("drawing", view=view)
            except (EngineError, EngineRefused) as exc:
                log.warning("view %s: %s", view, exc)
                kept = self._drawing_kept = (key, None)
            else:
                frame = {k: np.array(v) for k, v in
                         (answer.get("frame") or {}).items()}
                kept = self._drawing_kept = (key, (
                    Drawing(answer), frame, answer["scale"]))
        return kept[1]

    def _drawing_place(self, frame):
        """``(origin, metre)`` of the drawing in this view's pixels; None
        when the camera no longer looks at it square on."""
        corners = [self._world_to_pixel(QVector3D(*p)) for p in (
            frame["origin"], frame["origin"] + frame["right"],
            frame["origin"] + frame["up"])]
        if None in corners:
            return None
        o, r, u = map(np.array, corners)
        metre = float(np.hypot(*(r - o)))
        if metre < 1e-9 or np.abs(np.concatenate(
                [r - o - (metre, 0), u - o + (0, metre)])).max() > 0.02 * max(
                    metre, 1.0):
            return None
        return QPointF(*o), metre

    def _draw_drawing(self, painter: QPainter) -> None:
        found = self.drawing()
        if found is None or not found[1]:
            return
        drawing, frame, scale = found
        place = self._drawing_place(frame)
        if place is None:
            return
        origin, metre = place
        # The widths and the texts are those of the paper at the view's
        # scale, but never so thin or so small that they are lost.
        mm = max(metre * scale / 1000, 0.55)
        # On an image, not straight on the view: its OpenGL painter loses the
        # lines thinner than a pixel, whole ones at a time.
        ratio = self.devicePixelRatioF()
        now = (drawing, metre, origin.x(), origin.y(), mm, ratio, self.size())
        kept = getattr(self, "_drawing_image", None)
        if kept is None or kept[0] != now:
            image = QImage(self.size() * ratio,
                           QImage.Format_ARGB32_Premultiplied)
            image.setDevicePixelRatio(ratio)
            image.fill(0)
            on_image = QPainter(image)
            drawing.paint(on_image, metre, origin, min(mm, 3 / PIXEL))
            on_image.end()
            kept = self._drawing_image = (now, image)
        painter.drawImage(0, 0, kept[1])
        if self.scene.calc_failed:
            drawing.light(painter, metre, origin, self.scene.calc_failed,
                          FAILED)
        self._draw_drawing_selection(painter, drawing, origin, metre)

    def _draw_failed(self, painter: QPainter) -> None:
        """The pieces that do not pass the check, boxed in red in the free
        views; the drawings paint them themselves."""
        if self.scene.calc_shown is not None and self.drawing_view is None \
                and self._export_size is None:
            self.scene.calc_shown.paint(painter, self.world_to_pixels)
        failed, link = self.scene.calc_failed, self.scene.bim
        if not failed or link is None or self.drawing_view is not None \
                or self._export_size is not None:
            return
        from core.group import oriented_box_corners
        painter.save()
        painter.setPen(QPen(FAILED, 2))
        for n in failed:
            shown = link.shown.get(link.id_of(n))
            if shown is None or shown.group.hidden:
                continue
            at = [self._world_to_pixel(p) for p in oriented_box_corners(
                *self._group_obb(shown.group))]
            for i in range(8):
                for j in (i | 1, i | 2, i | 4):
                    if j != i and at[i] is not None and at[j] is not None:
                        painter.drawLine(QPointF(*at[i]), QPointF(*at[j]))
        painter.restore()

    def _draw_drawing_selection(self, painter, drawing, origin,
                                metre) -> None:
        """What is selected, outlined in the accent."""
        link = self.scene.bim
        from core.bim_link import element_id, number
        chosen = {number(element_id(g)) for g in self.scene.selection
                  if element_id(g) in link.shown}
        if link.picked is not None:
            chosen.add(link.picked)
        if chosen:
            from views.theme import accent_color
            drawing.light(painter, metre, origin, chosen, accent_color())

    def look_at_drawing(self) -> None:
        """Turn the camera square on to the drawing open here and fit it."""
        import math
        found = self.drawing()
        if found is None or not found[1]:
            return
        drawing, frame, _scale = found
        look = np.cross(frame["up"], frame["right"])    # into the drawing
        camera = self.camera
        camera.pitch = math.asin(max(-1.0, min(1.0, -float(look[2]))))
        camera.yaw = (-math.pi / 2 if abs(look[2]) > 0.999
                      else math.atan2(-float(look[1]), -float(look[0])))
        x0, y0, x1, y1 = drawing.box or (0.0, 0.0, 10.0, 8.0)
        corners = [frame["origin"] + frame["right"] * x + frame["up"] * y
                   for x in (x0, x1) for y in (y0, y1)]
        low, high = np.min(corners, 0), np.max(corners, 0)
        camera.fit_box(QVector3D(*low), QVector3D(*high))

    def _follow_drawing(self) -> None:
        """Turned away from the drawing, the view is a free one again."""
        if self.drawing_view is None:
            return
        found = self.drawing()
        if found is not None and found[1] and (
                self.camera.perspective
                or self._drawing_place(found[1]) is None):
            self.drawing_view = None

    def _drawing_style(self, style):
        """The style the model is drawn with under a drawing: white, in thin
        lines, without effects."""
        if getattr(self, "drawing_view", None) is None:
            return style
        kept = getattr(self, "_drawing_style_kept", None)
        if kept is None:
            from core.style import Style
            kept = self._drawing_style_kept = Style(
                name="drawing", face_mode="hidden_line", sky=False,
                background=(1.0, 1.0, 1.0), front_color=(1.0, 1.0, 1.0),
                back_color=(1.0, 1.0, 1.0), edge_color=(0.72, 0.73, 0.75),
                profiles=False, section_fill=False, section_cut_width=0.0)
        return kept

    def element_under(self, x: float, y: float) -> int | None:
        """The engine's number of the element drawn at a pixel."""
        found = self.drawing()
        place = found and found[1] and self._drawing_place(found[1])
        if not place:
            return None
        origin, metre = place
        return found[0].at((x - origin.x()) / metre,
                           (origin.y() - y) / metre, 6 / metre)
