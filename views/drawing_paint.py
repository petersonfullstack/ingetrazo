# SPDX-License-Identifier: GPL-3.0-or-later
"""The drawings of the BIM engine (plans, elevations, sections, sheets)
painted with Qt: over the view and on paper alike. A drawing is what
``pack::drawing`` of rust/ingetrazo_bim answers — runs of lines of one pen,
of fills, and texts and pictures, in metres of the view."""
from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QImage, QPainter,
                           QPainterPath, QPen, QPolygonF, QTransform)


class Drawing:
    """A drawing ready to be painted at any scale, over and over."""

    def __init__(self, answer: dict) -> None:
        self.runs = []
        points = []
        for run in answer["runs"]:
            kind = run["kind"]
            if kind == "lines":
                at = run["at"].reshape(-1, 2, 2)
                points.append(at.reshape(-1, 2))
                pen = run["pen"]
                self.runs.append(("lines", at, run["of"], pen["width"],
                                  QColor(*pen["color"]), pen["dashes"]))
            elif kind == "fills":
                at = run["at"].reshape(-1, 2)
                ends = np.cumsum(run["sizes"])
                rings = np.split(at, ends[:-1])
                points.append(at)
                self.runs.append(("fills", rings, run["of"],
                                  [QColor(*c) for c in
                                   run["colors"].reshape(-1, 4).tolist()]))
            elif kind == "text":
                points.append(np.array([run["at"]]))
                self.runs.append(("text", run))
            else:
                image = QImage.fromData(bytes(run["data"]))
                self.runs.append(("image", run, image))
        self.areas = [(a["at"].reshape(-1, 2), a["of"])
                      for a in answer["areas"]]
        #: ``(x0, y0, x1, y1)`` of all of it, None for an empty one.
        self.box = None
        if points:
            every = np.concatenate(points)
            self.box = (*every.min(0).tolist(), *every.max(0).tolist())

    def paint(self, p: QPainter, metre: float, origin: QPointF, mm: float,
              hidden=frozenset()) -> None:
        """Paint it with a metre ``metre`` long, its origin at ``origin`` and
        a millimetre of paper ``mm`` long (the widths and the texts); the
        elements in ``hidden`` are left out."""
        p.save()
        p.setRenderHint(QPainter.Antialiasing, True)
        scale = np.array((metre, -metre))
        move = np.array((origin.x(), origin.y()))
        for run in self.runs:
            if run[0] == "lines":
                self._lines(p, run, scale, move, mm, hidden)
            elif run[0] == "fills":
                p.setPen(Qt.NoPen)
                for ring, of, color in zip(run[1], run[2].tolist(), run[3]):
                    if of not in hidden:
                        p.setBrush(color)
                        p.drawPolygon(_polygon(ring * scale + move))
            elif run[0] == "text":
                if run[1]["of"] not in hidden:
                    self._text(p, run[1], scale, move, mm)
            elif run[1]["of"] not in hidden:
                self._image(p, run[1], run[2], scale, move)
        p.restore()

    @staticmethod
    def _lines(p, run, scale, move, mm, hidden) -> None:
        _kind, at, of, width, color, dashes = run
        if hidden:
            at = at[~np.isin(of, list(hidden))]
        thick = max(width * mm, 0.6)
        pen = QPen(color, thick, Qt.SolidLine, Qt.FlatCap if dashes
                   else Qt.SquareCap)
        if dashes:
            pen.setDashPattern([max(d * mm / thick, 0.01) for d in dashes])
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        flat = (at * scale + move).reshape(-1, 4)
        from PySide6.QtCore import QLineF
        p.drawLines([QLineF(*row) for row in flat.tolist()])

    @staticmethod
    def _text(p, run, scale, move, mm) -> None:
        font = QFont(run["font"]["family"] if run["font"]
                     and run["font"].get("family") else "Inter")
        if run["font"]:
            font.setBold(bool(run["font"].get("bold")))
            font.setItalic(bool(run["font"].get("italic")))
        # As outlines: at a pixel or two high the letters of a font are
        # moved to whole pixels and run into each other.
        big = 100
        font.setPixelSize(big)
        metrics = QFontMetricsF(font)
        high = metrics.capHeight() or big * 0.7
        k = run["size"] * mm / high
        x, y = np.array(run["at"]) * scale + move
        wide = metrics.horizontalAdvance(run["text"])
        left = {"left": 0.0, "right": -wide}.get(run["anchor"], -wide / 2)
        down = high / 2 if run["anchor"] == "middle" else 0.0
        path = QPainterPath()
        path.addText(QPointF(left, down), font, run["text"])
        p.save()
        p.translate(x, y)
        p.rotate(-math.degrees(run["angle"]))
        p.scale(k, k)
        p.fillPath(path, QColor(*(run["color"] or (30, 90, 170))))
        p.restore()

    @staticmethod
    def _image(p, run, image, scale, move) -> None:
        if image.isNull():
            return
        o, u, v = (np.array(run[k]) * scale for k in ("origin", "u", "v"))
        o = o + move
        w, h = image.width(), image.height()
        p.save()
        p.setTransform(QTransform(u[0] / w, u[1] / w, -v[0] / h, -v[1] / h,
                                  o[0] + v[0], o[1] + v[1]), True)
        if run["faded"]:
            p.setOpacity(p.opacity() / 3)
        p.drawImage(QRectF(0, 0, w, h), image)
        p.restore()

    def light(self, p: QPainter, metre: float, origin: QPointF, chosen,
              color: QColor) -> None:
        """The lines of the ``chosen`` elements over again in ``color``."""
        from PySide6.QtCore import QLineF
        scale = np.array((metre, -metre))
        move = np.array((origin.x(), origin.y()))
        p.save()
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(QPen(color, 2.4, Qt.SolidLine, Qt.RoundCap))
        for run in self.runs:
            if run[0] == "lines" and run[3] >= 0.17:
                at = run[1][np.isin(run[2], list(chosen))]
                if len(at):
                    flat = (at * scale + move).reshape(-1, 4)
                    p.drawLines([QLineF(*row) for row in flat.tolist()])
        tint = QColor(color)
        tint.setAlpha(40)
        p.setPen(Qt.NoPen)
        p.setBrush(tint)
        for ring, of in self.areas:
            if of in chosen:
                p.drawPolygon(_polygon(ring * scale + move))
        for run in self.runs:
            if run[0] == "fills":
                for ring, of in zip(run[1], run[2].tolist()):
                    if of in chosen:
                        p.drawPolygon(_polygon(ring * scale + move))
        p.restore()

    # ---- picking ----------------------------------------------------------------
    def at(self, x: float, y: float, reach: float) -> int | None:
        """The element drawn at the point (metres), its lines first, then
        what they enclose."""
        here = np.array((x, y))
        best, found = reach, None
        for run in self.runs:
            if run[0] != "lines":
                continue
            a, b = run[1][:, 0], run[1][:, 1]
            way = b - a
            long = np.maximum((way * way).sum(1), 1e-18)
            t = np.clip(((here - a) * way).sum(1) / long, 0.0, 1.0)
            off = np.hypot(*(a + way * t[:, None] - here).T)
            off[run[2] < 0] = np.inf
            if len(off) and off.min() <= best:
                k = int(off.argmin())
                best, found = off[k], int(run[2][k])
        if found is not None:
            return found
        from core.section import _inside
        for ring, of in reversed(self.areas):
            if _inside(here[None], ring)[0]:
                return int(of)
        for run in reversed(self.runs):
            if run[0] == "fills":
                for ring, of in zip(reversed(run[1]),
                                    reversed(run[2].tolist())):
                    if of >= 0 and _inside(here[None], ring)[0]:
                        return int(of)
        return None


def _polygon(points: np.ndarray) -> QPolygonF:
    return QPolygonF([QPointF(x, y) for x, y in points.tolist()])
