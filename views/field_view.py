# SPDX-License-Identifier: GPL-3.0-or-later
"""What is drawn of a slab, a raft or a wall: a map in colour of a moment, a
shear, a sag or the steel it asks for, with its value under the mouse and the
meshes over it; and the bars of a foundation, a wall or a stair, seen from
above and from its side."""
from __future__ import annotations

import math

import numpy as np
import shapely
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (QColor, QImage, QLinearGradient, QPainter,
                           QPainterPath, QPen, QPolygonF)
from PySide6.QtWidgets import QSizePolicy, QWidget

from core.calc_slabs import near
from core.i18n import tr
from core.units import localized
from views import theme

#: One hue from next to nothing to the most; and from one sign to the other,
#: grey where there is nothing.
RAMP = ("#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac",
        "#0e3d7e")
SIGNS = ("#a32a2b", "#dc5152", "#f0a3a3", None, "#9dc8f7", "#338ced",
         "#0f4a96")
#: What is used past all of it.
OVER = "#dc3c3d"
#: The bars, and those that go round others, as in the sheets.
BAR, HOOP, PICKED = "#1f6feb", "#2e9d62", "#e08a1e"
#: The sizes of the bars, mm, each always of its colour, on white and on black.
SIZES = {4.2: ("#666666", "#9c9c9c"), 5: ("#257de0", "#338ced"),
         6.3: ("#f47230", "#e76624"), 8: ("#00b894", "#00a888"),
         10: ("#f2a600", "#d28e05"), 12.5: ("#ee7fac", "#e24d8b"),
         16: ("#008a17", "#0aac23"), 20: ("#6a4ce2", "#9887ef"),
         25: ("#ec4647", "#eb6263"), 32: ("#191919", "#efefef")}
HOOPS = ("ring", "strap_hoop", "foot_hoop", "hoop", "pile_ring", "tie",
         "free", "hold")
CELLS = 130


def size_colour(d: float) -> str:
    """The colour of the bars of ``d``, m."""
    near = min(SIZES, key=lambda s: abs(s - d * 1000))
    return SIZES[near][QColor(theme.tokens()["canvas"]).lightness() < 128]


def shades(stops, values: np.ndarray) -> np.ndarray:
    """``values`` from 0 to 1 as rows of red, green and blue."""
    rgb = np.array([QColor(c).getRgb()[:3] for c in stops], float)
    at = np.linspace(0, 1, len(stops))
    return np.stack([np.interp(values, at, rgb[:, k]) for k in range(3)], -1)


class _Plane(QWidget):
    """A drawing in metres that fits the window, moved and brought nearer
    with the mouse."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMinimumSize(380, 300)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)
        self._zoom, self._pan, self._held = 1.0, QPointF(), None
        self.box = (0.0, 0.0, 1.0, 1.0)
        #: What is kept clear for the scale at the right.
        self.margin = 26

    def _scale(self) -> tuple:
        x0, y0, x1, y1 = self.box
        k = min((self.width() - 52 - self.margin) / max(x1 - x0, .3),
                (self.height() - 52) / max(y1 - y0, .3))
        return max(k, 1.0) * self._zoom, (x0 + x1) / 2, (y0 + y1) / 2

    def to(self, x: float, y: float) -> QPointF:
        k, cx, cy = self._scale()
        return QPointF((self.width() - self.margin) / 2 + (x - cx) * k
                       + self._pan.x(), self.height() / 2 - (y - cy) * k
                       + self._pan.y())

    def back(self, at: QPointF) -> tuple:
        k, cx, cy = self._scale()
        return ((at.x() - self._pan.x() - (self.width() - self.margin) / 2)
                / k + cx, (self.height() / 2 + self._pan.y() - at.y()) / k
                + cy)

    def mousePressEvent(self, event) -> None:  # noqa: N802 — Qt override
        if event.button() == Qt.MiddleButton:
            self._held = event.position(), QPointF(self._pan)
        elif event.button() == Qt.LeftButton:
            self.clicked_at(*self.back(event.position()))

    def clicked_at(self, x: float, y: float) -> None:
        """A click at a place."""

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 — Qt override
        if self._held is not None:
            start, pan = self._held
            self._pan = pan + event.position() - start
            self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 — Qt override
        if event.button() == Qt.MiddleButton:
            self._held = None

    def wheelEvent(self, event) -> None:  # noqa: N802 — Qt override
        at = event.position()
        x, y = self.back(at)
        self._zoom = min(max(self._zoom * 1.0015 ** event.angleDelta().y(),
                             .5), 30.0)
        self._pan += at - self.to(x, y)
        self.update()
        event.accept()


class FieldView(_Plane):
    #: The name of the panel clicked.
    picked = Signal(str)
    #: What the place under the mouse has, in words; "" off the drawing.
    told = Signal(str)
    #: A point given while two are asked for, in metres.
    pointed = Signal(float, float)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setAccessibleName(tr("Map in colour"))
        self.margin = 92
        #: ``(name, outline, points, values)`` of each part.
        self.parts: list = []
        self.unit, self.signed = "", False
        #: Past this it is over what there is.
        self.most: float | None = None
        self.holders: list = []
        #: The outlines of the bars over it: ``(outline, words, picked)``.
        self.meshes: list = []
        #: Instead of the map, the bars: ``(size, lines, picked)``.
        self.rods: list | None = None
        #: The points given so far, while two are asked for; and those shown.
        self.asking = False
        self.line: list = []
        self.chosen = ""
        self._images: list = []
        self._range = (0.0, 0.0)

    def show_map(self, parts, unit: str, signed: bool,
                 most: float | None = None) -> None:
        self.parts, self.unit = parts, unit
        self.signed, self.most = signed, most
        if parts:
            x0, y0, x1, y1 = shapely.union_all([p[1] for p in parts]).bounds
            self.box = x0, y0, x1, y1
            low = min(float(p[3].min(initial=0.0)) for p in parts)
            high = max(float(p[3].max(initial=0.0)) for p in parts)
            self._range = low, high
        self._images = [self._image(*p[1:]) for p in parts] \
            if self.rods is None else []
        self.update()

    def _colours(self, values: np.ndarray) -> np.ndarray:
        low, high = self._range
        if self.signed:
            far = max(-low, high, 1e-9)
            grey = "#383838" if QColor(theme.tokens()["canvas"]
                                       ).lightness() < 128 else "#efefef"
            stops = [c or grey for c in SIGNS]
            return shades(stops, (values / far + 1) / 2)
        out = shades(RAMP, values / max(self.most or high, 1e-9))
        if self.most is not None:
            out[values > self.most * 1.001] = QColor(OVER).getRgb()[:3]
        return out

    def _image(self, area, at, values) -> tuple:
        x0, y0, x1, y1 = area.bounds
        step = max(x1 - x0, y1 - y0, .1) / CELLS
        nx, ny = (max(int(math.ceil((b - a) / step)), 2) for a, b in (
            (x0, x1), (y0, y1)))
        xs = x0 + (np.arange(nx) + .5) * (x1 - x0) / nx
        ys = y1 - (np.arange(ny) + .5) * (y1 - y0) / ny
        spots = np.stack(np.meshgrid(xs, ys), -1).reshape(-1, 2)
        inside = shapely.contains_xy(area, *spots.T)
        rgba = np.zeros((len(spots), 4), np.uint8)
        got = np.zeros(len(spots))
        on = np.flatnonzero(inside)
        for part in np.array_split(on, max(len(on) // 2500, 1)):
            if len(part):
                got[part] = near(at, values, spots[part])
        rgba[on, :3] = self._colours(got[on])
        rgba[on, 3] = 255
        kept = rgba.reshape(ny, nx, 4).copy()
        image = QImage(kept.data, nx, ny, 4 * nx, QImage.Format_RGBA8888)
        return image.copy(), (x0, y0, x1, y1)

    def paintEvent(self, _event) -> None:  # noqa: N802 — Qt override
        look = theme.tokens()
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing
                         | QPainter.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor(look["canvas"]))
        ink = QColor(look["text"])
        for image, (x0, y0, x1, y1) in self._images:
            p.drawImage(QRectF(self.to(x0, y1), self.to(x1, y0)), image)
        for h in self.holders:
            p.setPen(QPen(ink, 1))
            fill = QColor(ink)
            fill.setAlpha(50)
            p.setBrush(fill)
            p.drawPolygon(self._ring(h))
        for name, area, *_rest in self.parts:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(look["accent"]) if name == self.chosen
                          else ink, 2 if name == self.chosen else 1))
            for g in shapely.get_parts(area):
                path = QPainterPath()
                for ring in (g.exterior, *g.interiors):
                    path.addPolygon(QPolygonF([self.to(*c[:2]) for c
                                               in ring.coords]))
                p.drawPath(path)
            c = area.representative_point()
            self._write(p, self.to(c.x, c.y), name, look)
        for d, lines, chosen in sorted(self.rods or (), key=lambda r: r[2]):
            p.setPen(QPen(QColor(size_colour(d)), 2.4 if chosen else 1.2))
            for a, b in lines:
                p.drawLine(self.to(*a[:2]), self.to(*b[:2]))
        for area, words, chosen in self.meshes:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(PICKED if chosen else look["muted"]), 2
                          if chosen else 1, Qt.SolidLine if chosen
                          else Qt.DashLine))
            for g in shapely.get_parts(area):
                if g.geom_type == "Polygon":
                    p.drawPolygon(self._ring(g))
            if chosen and words:
                c = area.centroid
                self._write(p, self.to(c.x, c.y) + QPointF(0, 16), words,
                            look)
        if self.line:
            at = [self.to(*q) for q in self.line]
            p.setPen(QPen(QColor(PICKED), 2))
            p.setBrush(QColor(look["canvas"]))
            if len(at) > 1:
                p.drawLine(at[0], at[1])
            for q in at:
                p.drawEllipse(q, 4, 4)
        if self.rods is not None:
            self._sizes(p, look)
        elif self.parts:
            self._legend(p, look)
        p.end()

    def _sizes(self, p, look) -> None:
        """What colour each size is."""
        x, y = self.width() - 84, 40
        for d in sorted({r[0] for r in self.rods}):
            p.setPen(QPen(QColor(size_colour(d)), 3))
            p.drawLine(QPointF(x, y), QPointF(x + 18, y))
            p.setPen(QColor(look["text"]))
            p.drawText(QPointF(x + 24, y + 4), "ø " + localized(
                f"{d * 1000:g}"))
            y += 18

    def _ring(self, area) -> QPolygonF:
        return QPolygonF([self.to(*c[:2]) for c in area.exterior.coords])

    def _write(self, p, at, words, look) -> None:
        room = p.fontMetrics().boundingRect(words).adjusted(-3, -1, 3, 1)
        room.moveCenter(at.toPoint())
        halo = QColor(look["canvas"])
        halo.setAlpha(200)
        p.fillRect(room, halo)
        p.setPen(QColor(look["text"]))
        p.drawText(room, Qt.AlignCenter, words)

    def _legend(self, p, look) -> None:
        low, high = self._range
        if self.signed:
            far = max(-low, high, 1e-9)
            low, high = -far, far
        else:
            low, high = 0.0, self.most or max(high, 1e-9)
        x, top, tall = self.width() - 84, 40, min(self.height() - 90, 220)
        bar = QLinearGradient(0, top + tall, 0, top)
        for t in np.linspace(0, 1, 13):
            bar.setColorAt(float(t), QColor(*(int(v) for v in self._colours(
                np.array([low + (high - low) * t]))[0])))
        p.fillRect(QRectF(x, top, 14, tall), bar)
        p.setPen(QColor(look["text"]))
        p.drawText(QPointF(x, top - 12), self.unit)
        for t in (0, .5, 1):
            p.drawText(QPointF(x + 19, top + tall * (1 - t) + 4),
                       said(low + (high - low) * t))
        if self.most is not None and self._range[1] > self.most * 1.001:
            p.fillRect(QRectF(x, top + tall + 14, 14, 14), QColor(OVER))
            p.drawText(QPointF(x + 19, top + tall + 26), f"> {said(high)}")

    def value_at(self, x: float, y: float) -> tuple | None:
        """The part there and what it has."""
        for name, area, at, values in self.parts:
            if shapely.contains_xy(area, x, y):
                return name, float(near(at, values, (x, y))[0])
        return None

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 — Qt override
        super().mouseMoveEvent(event)
        x, y = self.back(event.position())
        got = self.value_at(x, y)
        place = "" if got is None else localized(
            f"{got[0]} · x {x:.2f} · y {y:.2f} m")
        self.told.emit(place if got is None or self.rods is not None else
                       f"{place}: {said(got[1])} {self.unit}")

    def clicked_at(self, x: float, y: float) -> None:
        if self.asking:
            self.pointed.emit(x, y)
            return
        got = self.value_at(x, y)
        if got is not None:
            self.picked.emit(got[0])


def said(value: float) -> str:
    places = 0 if abs(value) >= 100 else 1 if abs(value) >= 10 else 2
    text = f"{value:.{places}f}"
    return localized(text if float(text) else "0")


class RodsView(_Plane):
    """Outlines and bars in one plane."""

    #: The place of the bars clicked.
    picked = Signal(int)

    def __init__(self, title: str, parent=None) -> None:
        super().__init__(parent)
        self.setAccessibleName(title)
        self.setMinimumSize(300, 220)
        self.title = title
        self.outlines: list = []
        self.holes: list = []
        #: ``(place, use, lines)``, each line rows of two numbers.
        self.rods: list = []
        self.chosen = -1

    def show_bars(self, outlines, rods, chosen: int = -1, holes=()) -> None:
        self.outlines, self.rods, self.chosen = outlines, rods, chosen
        self.holes = list(holes)
        pts = [np.asarray(o, float) for o in outlines] + [
            np.asarray(v, float) for _k, _u, lines in rods for v in lines]
        if pts:
            all_ = np.concatenate(pts)
            self.box = (*all_.min(0), *all_.max(0))
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802 — Qt override
        look = theme.tokens()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(look["canvas"]))
        fill = QColor(look["muted"])
        fill.setAlpha(45)
        p.setPen(QPen(QColor(look["text"]), 1))
        p.setBrush(fill)
        for ring in self.outlines:
            p.drawPolygon(QPolygonF([self.to(*q) for q in ring]))
        p.setBrush(QColor(look["canvas"]))
        for ring in self.holes:
            p.drawPolygon(QPolygonF([self.to(*q) for q in ring]))
        p.setBrush(Qt.NoBrush)
        for last in (False, True):        # the one picked over the others
            for k, use, lines in self.rods:
                if (k == self.chosen) != last:
                    continue
                p.setPen(QPen(QColor(PICKED if last else HOOP if use in HOOPS
                                     else BAR), 2.2 if last else 1.2))
                for v in lines:
                    at = [self.to(*q) for q in v]
                    if math.dist(at[0].toTuple(), at[-1].toTuple()) < 1.5 \
                            and all(math.dist(at[0].toTuple(), q.toTuple())
                                    < 1.5 for q in at):
                        p.drawEllipse(at[0], 2.2, 2.2)
                    else:
                        p.drawPolyline(QPolygonF(at))
        p.setPen(QColor(look["muted"]))
        p.drawText(QPointF(10, 18), self.title)
        p.end()

    def clicked_at(self, x: float, y: float) -> None:
        here = shapely.Point(x, y)
        reach = 6 / self._scale()[0]
        best = min(((shapely.distance(shapely.linestrings(np.asarray(
            v, float)) if len(v) > 1 else shapely.Point(v[0]), here), k)
            for k, _u, lines in self.rods for v in lines), default=None)
        if best is not None and best[0] <= reach:
            self.picked.emit(best[1])
