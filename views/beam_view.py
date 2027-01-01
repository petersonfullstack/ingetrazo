# SPDX-License-Identifier: GPL-3.0-or-later
"""A line of beams with its bars, drawn whole: the bars pulled apart above and
under it, its elevation with what holds it, the steel asked for and the steel
there is all along it, the stirrups, and the diagram of a force. One upright
line follows the mouse through all of them and says the two at that place.

A bar is picked with a click; its ends are dragged along the beam, and the
drawing follows."""
from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QSizePolicy, QWidget

from core import calc_beam_bars
from core.i18n import tr
from core.units import localized
from views import theme

#: What the bars and the graphs are drawn with.
LOW, HIGH, SIDES, HOOPS = "#1f6feb", "#c2571a", "#7a5cc4", "#2e9d62"
SHORT = "#d64545"
ROW, EDGE = 21, 46
#: The forces drawn at the foot: their words, what they are read from, and
#: which way up they go.
FORCES = {"moment": ("Moment", "m", "kNm", -1), "shear": ("Shear", "v", "kN",
                                                         1),
          "torsion": ("Torsion", "t", "kNm", 1), "axial": ("Axial force", "n",
                                                           "kN", 1)}


def _n(value: float, places: int = 2) -> str:
    text = f"{value:.{places}f}"
    return localized(text if float(text) else f"{0:.{places}f}")


class BeamView(QWidget):
    #: The place in :attr:`bars` of the one picked, -1 for none.
    picked = Signal(int)
    #: A bar was dragged: its place, and its new ends.
    dragged = Signal(int, float, float)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumSize(520, 420)
        self.setFocusPolicy(Qt.StrongFocus)
        self.run = self.verdict = None
        self.bars: list = []
        self.loops: list = []
        self.lattice = None
        self.chosen = -1
        self.what = "moment"
        #: The combination drawn; None for the envelope.
        self.which: int | None = None
        self._x: float | None = None
        self._rows: dict = {}
        self._grab: tuple | None = None

    def show_design(self, run, design, verdict) -> None:
        self.run, self.verdict = run, verdict
        self.bars, self.loops = design.bars, design.loops
        self.lattice = design.lattice
        if self.chosen >= len(self.bars):
            self.chosen = -1
        self.setAccessibleName(run.name)
        self.update()

    # ---- metres and pixels ---------------------------------------------------------
    def _span(self) -> tuple:
        ends = [k for s in self.run.stretches for k in s.ends]
        low, high = min(ends), max(ends)
        return low, (self.width() - 2 * EDGE) / max(high - low, .1)

    def _at(self, x: float) -> float:
        low, metre = self._span()
        return EDGE + (x - low) * metre

    def where(self, px: float) -> float:
        low, metre = self._span()
        return low + (px - EDGE) / metre

    def _stack(self) -> dict:
        """The rows of the bars pulled apart, and where each part of the
        drawing begins and ends."""
        rows: dict = {}
        top = [i for i, b in enumerate(self.bars) if b.face == "high"]
        low = [i for i, b in enumerate(self.bars) if b.face == "low"]
        sides = [i for i, b in enumerate(self.bars) if b.face == "sides"]

        def spread(some, order) -> int:
            lanes: list = []
            for i in order(some):
                b = self.bars[i]
                for k, lane in enumerate(lanes):
                    if all(b.a > o.b + .05 or b.b < o.a - .05 for o in lane):
                        lane.append(b)
                        rows[i] = k
                        break
                else:
                    rows[i] = len(lanes)
                    lanes.append([b])
            return len(lanes)
        up = spread(top, lambda s: sorted(s, key=lambda i: (
            self.bars[i].layer, not self.bars[i].base, self.bars[i].a)))
        down = spread(low + sides, lambda s: sorted(s, key=lambda i: (
            self.bars[i].face == "sides", self.bars[i].layer,
            not self.bars[i].base, self.bars[i].a)))
        out = {"top": 20.0}
        out["beam"] = out["top"] + max(up, 1) * ROW + 8
        deep = min(max(self.height() * .11, 40), 78)
        out["low"] = out["beam"] + deep + 18
        rest = out["low"] + max(down, 1) * ROW + 12
        room = max(self.height() - rest - 18, 150)
        out["steel"] = rest
        out["hoops"] = rest + room * .50
        out["force"] = rest + room * .68
        out["end"] = rest + room
        out["deep"] = deep
        self._rows = {}
        for i, k in rows.items():
            high = self.bars[i].face == "high"
            y = (out["beam"] - 8 - (up - k) * ROW + ROW / 2) if high else (
                out["low"] + k * ROW + ROW / 2)
            self._rows[i] = y
        return out

    # ---- drawing -----------------------------------------------------------------------
    def paintEvent(self, _event) -> None:  # noqa: N802 — Qt override
        look = theme.tokens()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(look["canvas"]))
        if self.run is None:
            return
        small = QFont(self.font())
        small.setPointSizeF(8)
        p.setFont(small)
        y = self._stack()
        self._elevation(p, y, look)
        for i in self._rows:
            self._bar(p, i, y, look)
        self._steel(p, y, look)
        self._hoops(p, y, look)
        self._force(p, y, look)
        self._mouse(p, y, look)

    def _elevation(self, p, y, look) -> None:
        run, top, deep = self.run, y["beam"], y["deep"]
        text, muted = QColor(look["text"]), QColor(look["muted"])
        most = float(run.height.max())
        body = QColor(look["muted"])
        body.setAlpha(38)
        for s in run.stretches:
            a, b = (self._at(v) for v in s.ends)
            tall = deep * s.member.height / most
            p.setPen(QPen(text, 1.2))
            p.setBrush(body)
            p.drawRect(QRectF(a, top, b - a, tall))
        for h in run.holds:
            a, b = self._at(h.low), self._at(h.high)
            p.setPen(QPen(text, 1.2, Qt.SolidLine if h.kind != "beam"
                          else Qt.DashLine))
            p.setBrush(QColor(look["panel"]))
            p.drawRect(QRectF(a, top if h.kind == "beam" else top - 5, b - a,
                              deep + (0 if h.kind == "beam" else 14)))
            p.setPen(text)
            p.drawText(QRectF((a + b) / 2 - 40, 2, 80, 15), Qt.AlignCenter,
                       h.name)
        for g in run.hung:
            x = self._at(g.x)
            half = max(4.0, .06 * self._span()[1])
            p.setPen(QPen(muted, 1, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            p.drawRect(QRectF(x - half, top, 2 * half, deep * .8))
            p.setPen(muted)
            p.drawText(QRectF(x - 40, top + deep * .8 - 14, 80, 13),
                       Qt.AlignCenter, g.name)
        # The stirrups, stretch by stretch.
        ink = QColor(HOOPS)
        ink.setAlpha(150)
        p.setPen(QPen(ink, 1))
        for s in self.loops:
            step = max(s.spacing, 3 / self._span()[1])
            x = s.a
            while x <= s.b + 1e-6:
                p.drawLine(QPointF(self._at(x), top + 3), QPointF(
                    self._at(x), top + deep - 3))
                x += step
        if self.lattice:
            g = self.lattice
            half = calc_beam_bars.PITCH / 2
            pts, x, up = [], g.a, False
            while x <= g.b + 1e-6:
                pts.append(QPointF(self._at(x), top + (8 if up else deep
                                                       - 5)))
                x, up = x + half, not up
            p.drawPolyline(QPolygonF(pts))
            p.setPen(muted)
            p.drawText(QRectF(self._at(g.a), top + deep + 1, self._at(g.b)
                              - self._at(g.a), 14), Qt.AlignCenter,
                       f"{g.count} × {g.name}")
        p.setPen(muted)
        for s in self.loops:
            words = f"{s.count} ø {localized(f'{s.d * 1000:g}')} " \
                f"{tr('every')} {_n(s.spacing * 100, 1).rstrip('0').rstrip(',.')}"
            if s.legs > 2:
                words += f" ({s.legs} {tr('legs')})"
            a, b = self._at(s.a), self._at(s.b)
            if p.fontMetrics().horizontalAdvance(words) > b - a:
                words = f"{tr('every')} {s.spacing * 100:.0f}"
            p.drawText(QRectF(a, top + deep + 1, max(b - a, 30), 14),
                       Qt.AlignCenter, words)
        # Its bars, where they lie.
        for i, b in enumerate(self.bars):
            k = run.at((b.a + b.b) / 2)
            h = float(run.height[k])
            z = run.cover + .005 + b.d / 2 + b.layer * (b.d + max(b.d, .02))
            z = h / 2 if b.face == "sides" else h - z if b.face == "low" \
                else z
            at = top + deep * z / most
            p.setPen(QPen(QColor(self._ink(b)), 2.4 if i == self.chosen
                          else 1.4))
            p.drawLine(QPointF(self._at(b.a), at), QPointF(self._at(b.b),
                                                           at))

    @staticmethod
    def _ink(b) -> str:
        return {"low": LOW, "high": HIGH, "sides": SIDES}[b.face]

    def _bar(self, p, i: int, y, look) -> None:
        b, at = self.bars[i], self._rows[i]
        a, c = self._at(b.a), self._at(b.b)
        way = 1 if b.face == "high" else -1
        ring = [QPointF(a, at), QPointF(c, at)]
        if b.legs[0]:
            ring.insert(0, QPointF(a, at + way * 7))
        if b.legs[1]:
            ring.append(QPointF(c, at + way * 7))
        chosen = i == self.chosen
        p.setPen(QPen(QColor(self._ink(b)), 2.8 if chosen else 1.8))
        p.drawPolyline(QPolygonF(ring))
        words = f"{b.count * (2 if b.face == 'sides' else 1)} ø " \
            f"{localized(f'{b.d * 1000:g}')} C={b.length * 100:.0f}"
        if b.layer:
            words += f" ({tr('layer {n}', n=b.layer + 1)})"
        wide = p.fontMetrics().horizontalAdvance(words) + 8
        box = QRectF((a + c) / 2 - wide / 2, at - 13.5, wide, 13)
        halo = QColor(look["canvas"])
        halo.setAlpha(215)
        p.fillRect(box, halo)
        p.setPen(QColor(look["text"] if chosen else look["muted"]))
        p.drawText(box, Qt.AlignCenter, words)
        if chosen:
            p.setBrush(QColor(look["panel"]))
            p.setPen(QPen(QColor(self._ink(b)), 1.6))
            for x in (a, c):
                p.drawRect(QRectF(x - 4, at - 4, 8, 8))

    def _steel(self, p, y, look) -> None:
        """The steel asked for, filled, against the one there is, in lines:
        the top above and the bottom under, as they lie."""
        v, run = self.verdict, self.run
        top, end = y["steel"], y["hoops"] - 8
        want = v.asked
        most = max(float(np.max(k)) for k in (
            want.low_far, want.high_far, v.low, v.high)) or 1e-6
        zero, unit = (top + end) / 2, (end - top) / 2 / most / 1.08
        self._title(p, top, tr("Steel, cm²: asked for (filled; paler, the "
                               "least of the code) and placed (line)"),
                    look)
        for need, bare, have, ink, way, ruled in (
                (want.high_far, want.high, v.high, HIGH, -1,
                 want.ruled_high),
                (want.low_far, want.low, v.low, LOW, 1, want.ruled_low)):
            # Paler where it is the least of the code that rules.
            self._area(p, np.where(ruled, 0, need), zero, way * unit, ink,
                       70)
            self._area(p, np.where(ruled, need, 0), zero, way * unit, ink,
                       26)
            self._curve(p, bare, zero, way * unit, ink, .8, Qt.DotLine)
            self._curve(p, have, zero, way * unit, ink, 1.9)
            self._short(p, need, have, zero, way * unit)
        p.setPen(QPen(QColor(look["text"]), 1))
        p.drawLine(QPointF(self._at(run.x[0]), zero), QPointF(self._at(
            run.x[-1]), zero))

    def _hoops(self, p, y, look) -> None:
        v = self.verdict
        want = v.asked
        need = np.maximum(want.hoops, want.least_hoops)
        most = max(float(need.max()), float(v.hoops.max()), 1e-6)
        top, zero = y["hoops"], y["force"] - 10
        unit = (zero - top - 14) / most
        self._title(p, top, tr("Stirrups, cm²/m"), look)
        self._area(p, need, zero, -unit, HOOPS, 60)
        self._curve(p, want.least_hoops, zero, -unit, HOOPS, .8, Qt.DotLine)
        self._curve(p, v.hoops, zero, -unit, HOOPS, 1.9)
        inside = np.zeros(len(self.run.x), bool)
        for s in self.run.spans:
            inside |= (self.run.x > s.low + .15) & (self.run.x < s.high - .15)
        self._short(p, np.where(inside, need, 0), v.hoops, zero, -unit)
        p.setPen(QPen(QColor(look["text"]), 1))
        p.drawLine(QPointF(self._at(self.run.x[0]), zero), QPointF(self._at(
            self.run.x[-1]), zero))

    def _force(self, p, y, look) -> None:
        name, col, unit_, way = FORCES[self.what]
        rows = getattr(self.run, col)
        curves = [rows.min(0), rows.max(0)] if self.which is None else [
            rows[self.which]]
        low = min(0.0, *(float(c.min()) for c in curves))
        high = max(0.0, *(float(c.max()) for c in curves))
        top, end = y["force"], y["end"]
        unit = (end - top - 18) / max(high - low, 1e-6)
        zero = top + 15 + (high if way > 0 else -low) * unit
        self._title(p, top, f"{tr(name)}, {unit_}", look)
        muted = QColor(look["muted"])
        for c, ink in zip(curves, (HIGH, LOW) if len(curves) > 1
                          else (LOW,)):
            self._area(p, c, zero, -way * unit, ink, 34)
            self._curve(p, c, zero, -way * unit, ink, 1.5)
        p.setPen(QPen(QColor(look["text"]), 1))
        p.drawLine(QPointF(self._at(self.run.x[0]), zero), QPointF(self._at(
            self.run.x[-1]), zero))
        # The most of each span, and where the moment goes through zero.
        p.setPen(muted)
        said: list = []
        for s in self.run.spans:
            here = np.flatnonzero((self.run.x >= s.a) & (self.run.x <= s.b))
            for c in curves:
                for k in (int(c[here].argmax()), int(c[here].argmin())):
                    value = float(c[here[k]])
                    if abs(value) < .04 * max(high, -low):
                        continue
                    at = QPointF(self._at(self.run.x[here[k]]),
                                 zero - way * unit * value)
                    down = (value > 0) == (way < 0)
                    box = QRectF(at.x() - 28, at.y() + (1 if down else -14),
                                 56, 13)
                    if not any(box.intersects(o) for o in said):
                        said.append(box)
                        p.drawText(box, Qt.AlignCenter, _n(value, 1))
            if self.what == "moment" and self.which is not None:
                c = curves[0][here]
                for k in np.flatnonzero(c[:-1] * c[1:] < 0):
                    x = self._at(self.run.x[here[k]])
                    p.drawEllipse(QPointF(x, zero), 3, 3)

    def _title(self, p, top, words, look) -> None:
        p.setPen(QColor(look["muted"]))
        p.drawText(QRectF(4, top - 1, self.width() - 8, 13), Qt.AlignLeft
                   | Qt.AlignVCenter, words)

    def _points(self, curve, zero, unit) -> list:
        return [QPointF(self._at(x), zero + unit * float(v))
                for x, v in zip(self.run.x, curve)]

    def _area(self, p, curve, zero, unit, ink, alpha) -> None:
        fill = QColor(ink)
        fill.setAlpha(alpha)
        p.setPen(Qt.NoPen)
        p.setBrush(fill)
        ring = self._points(curve, zero, unit)
        p.drawPolygon(QPolygonF([QPointF(ring[0].x(), zero), *ring,
                                 QPointF(ring[-1].x(), zero)]))

    def _curve(self, p, curve, zero, unit, ink, wide, how=Qt.SolidLine
               ) -> None:
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(ink), wide, how))
        p.drawPolyline(QPolygonF(self._points(curve, zero, unit)))

    def _short(self, p, need, have, zero, unit) -> None:
        """Where there is less than what is asked for, in red."""
        bad = need > have * 1.002 + 1e-7
        p.setPen(QPen(QColor(SHORT), 3))
        x = self.run.x
        for k in np.flatnonzero(bad[:-1] & bad[1:]):
            p.drawLine(QPointF(self._at(x[k]), zero), QPointF(self._at(
                x[k + 1]), zero))

    def _mouse(self, p, y, look) -> None:
        if self._x is None or self.verdict is None:
            return
        run, v = self.run, self.verdict
        k = run.at(min(max(self._x, float(run.x[0])), float(run.x[-1])))
        x = float(run.x[k])
        at = self._at(x)
        p.setPen(QPen(QColor(look["muted"]), 1, Qt.DashLine))
        p.drawLine(QPointF(at, 18), QPointF(at, y["end"]))
        start = next((s.a for s in run.spans if s.a - 1e-6 <= x <= s.b
                      + 1e-6), 0.0)
        want = v.asked
        name, col, unit, _way = FORCES[self.what]
        rows = getattr(run, col)[:, k]
        force = f"{_n(rows.min(), 1)} / {_n(rows.max(), 1)}" \
            if self.which is None else _n(rows[self.which], 1)
        lines = [
            (look["text"], f"{_n(x - start)} m"),
            (HIGH, tr("top: {need} of {have} cm²", need=_n(
                want.high_far[k] * 1e4), have=_n(v.high[k] * 1e4))),
            (LOW, tr("bottom: {need} of {have} cm²", need=_n(
                want.low_far[k] * 1e4), have=_n(v.low[k] * 1e4))),
            (HOOPS, tr("stirrups: {need} of {have} cm²/m", need=_n(max(
                want.hoops[k], want.least_hoops[k]) * 1e4), have=_n(
                    v.hoops[k] * 1e4))),
            (look["muted"], f"{tr(name)}: {force} {unit}")]
        wide = max(p.fontMetrics().horizontalAdvance(t) for _c, t in
                   lines) + 14
        left = at + 10 if at + 14 + wide < self.width() else at - wide - 10
        box = QRectF(left, y["steel"] + 4, wide, 15 * len(lines) + 6)
        p.setPen(QPen(QColor(look["line_strong"]), 1))
        p.setBrush(QColor(look["panel"]))
        p.drawRoundedRect(box, 4, 4)
        for n, (ink, words) in enumerate(lines):
            p.setPen(QColor(ink))
            p.drawText(QRectF(box.left() + 7, box.top() + 3 + 15 * n, wide,
                              15), Qt.AlignLeft | Qt.AlignVCenter, words)

    # ---- the mouse ----------------------------------------------------------------------
    def _over(self, at) -> tuple:
        """The bar at a place and which end of it, or None."""
        if self.run is None:
            return -1, None
        for i in sorted(self._rows, key=lambda i: i != self.chosen):
            b, y = self.bars[i], self._rows[i]
            if abs(at.y() - y) > 8:
                continue
            a, c = self._at(b.a), self._at(b.b)
            if i == self.chosen:
                if abs(at.x() - a) < 7:
                    return i, 0
                if abs(at.x() - c) < 7:
                    return i, 1
            if a - 4 <= at.x() <= c + 4:
                return i, None
        return -1, None

    def mousePressEvent(self, event) -> None:  # noqa: N802 — Qt override
        if event.button() != Qt.LeftButton:
            return
        i, end = self._over(event.position())
        if end is not None:
            b = self.bars[i]
            self._grab = (i, end, b.a, b.b)
            return
        if i != self.chosen:
            self.chosen = i
            self.picked.emit(i)
            self.update()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 — Qt override
        if self.run is None:
            return
        at = event.position()
        self._x = self.where(at.x())
        if self._grab is not None:
            i, end, a, b = self._grab
            x = math.floor(self._x / .05 + .5) * .05
            # To the last face of the last support, it goes to its end.
            low, high = (self.run.x[0], self.run.x[-1])
            pair = [a, b]
            pair[end] = min(max(x, float(low) - 1), float(high) + 1)
            if pair[1] - pair[0] > .20:
                self.dragged.emit(i, float(pair[0]), float(pair[1]))
        else:
            _i, end = self._over(at)
            self.setCursor(Qt.SizeHorCursor if end is not None
                           else Qt.ArrowCursor)
        self.update()

    def mouseReleaseEvent(self, _event) -> None:  # noqa: N802 — Qt override
        if self._grab is not None:
            self._grab = None
            self.dragged.emit(-1, math.nan, math.nan)

    def leaveEvent(self, _event) -> None:  # noqa: N802 — Qt override
        self._x = None
        self.update()


class SectionView(QWidget):
    """The section of a beam at a place, or of a column, with its bars; those
    clicked are picked. ``shapes``: what goes round them, in place of a
    stirrup along its sides."""

    changed = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.pickable = False
        self.picked: set = set()
        self.shapes: list = []
        self.setMinimumSize(150, 150)
        self.size_ = (0.0, 0.0)
        self.round = False
        self.dots: list = []
        self.inset = .03
        self.words = ""

    def show_section(self, size, dots, inset, words="", round=False) -> None:
        """``dots``: rows of ``x, y, diameter, colour`` from its middle."""
        self.size_, self.dots, self.inset = size, list(dots), inset
        self.words, self.round = words, round
        self.setAccessibleName(words)
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802 — Qt override
        look = theme.tokens()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(look["canvas"]))
        w, h = self.size_
        if not w or not h:
            return
        k = min((self.width() - 60) / w, (self.height() - 44) / h)
        cx, cy = self.width() / 2, (self.height() - 14) / 2
        p.setPen(QPen(QColor(look["text"]), 1.4))
        body = QColor(look["muted"])
        body.setAlpha(38)
        p.setBrush(body)
        box = QRectF(cx - w * k / 2, cy - h * k / 2, w * k, h * k)
        (p.drawEllipse if self.round else p.drawRect)(box)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(HOOPS), 1.6))
        t = self.inset * k
        inner = box.adjusted(t, t, -t, -t)
        if self.round:
            p.drawEllipse(inner)
        elif self.shapes:
            for line in self.shapes:
                p.drawPolyline([QPointF(cx + x * k, cy - y * k)
                                for x, y in line])
        else:
            p.drawRoundedRect(inner, 4, 4)
        p.setPen(Qt.NoPen)
        for i, (x, y, d, ink) in enumerate(self.dots):
            p.setBrush(QColor(ink))
            r = max(d * k / 2, 2.4)
            p.drawEllipse(QPointF(cx + x * k, cy - y * k), r, r)
            if i in self.picked:
                p.setPen(QPen(QColor(look["text"]), 1.4))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(QPointF(cx + x * k, cy - y * k), r + 3, r + 3)
                p.setPen(Qt.NoPen)
        small = QFont(self.font())
        small.setPointSizeF(8)
        p.setFont(small)
        p.setPen(QColor(look["muted"]))
        p.drawText(QRectF(0, self.height() - 16, self.width(), 14),
                   Qt.AlignCenter, self.words)


    def mousePressEvent(self, event) -> None:  # noqa: N802 — Qt override
        w, h = self.size_
        if not w or not h or not self.dots or not self.pickable:
            return
        k = min((self.width() - 60) / w, (self.height() - 44) / h)
        at = event.position()
        x = (at.x() - self.width() / 2) / k
        y = ((self.height() - 14) / 2 - at.y()) / k
        near = [math.hypot(a - x, b - y) for a, b, _d, _i in self.dots]
        i = min(range(len(near)), key=near.__getitem__)
        if near[i] * k < 12:
            self.picked ^= {i}
            self.update()
            self.changed.emit()


class InteractionView(QWidget):
    """What a column resists with one axial force, all round, and the moments
    of every combination (each brought to that force by how much it uses)."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMinimumSize(170, 170)
        self.ring = np.zeros((0, 2))
        self.dots: list = []
        self.words = ""

    def show_ring(self, ring, dots, words="") -> None:
        """``dots``: rows of ``Mx, My, whether it passes``."""
        self.ring, self.dots, self.words = np.asarray(ring), list(dots), words
        self.setAccessibleName(words)
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802 — Qt override
        look = theme.tokens()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(look["canvas"]))
        if not len(self.ring):
            return
        every = np.abs(np.concatenate([self.ring, np.array(
            [d[:2] for d in self.dots] or [(0, 0)])]))
        half_w, half_h = self.width() / 2 - 16, self.height() / 2 - 22
        kx = half_w / max(float(every[:, 0].max()), 1e-6)
        ky = half_h / max(float(every[:, 1].max()), 1e-6)
        cx, cy = self.width() / 2, self.height() / 2 - 6
        p.setPen(QPen(QColor(look["muted"]), 1, Qt.DotLine))
        p.drawLine(QPointF(8, cy), QPointF(self.width() - 8, cy))
        p.drawLine(QPointF(cx, 8), QPointF(cx, self.height() - 26))
        fill = QColor(LOW)
        fill.setAlpha(34)
        p.setPen(QPen(QColor(LOW), 1.6))
        p.setBrush(fill)
        p.drawPolygon(QPolygonF([QPointF(cx + x * kx, cy - y * ky)
                                 for x, y in self.ring]))
        p.setPen(Qt.NoPen)
        for x, y, good in self.dots:
            p.setBrush(QColor(HOOPS if good else SHORT))
            p.drawEllipse(QPointF(cx + x * kx, cy - y * ky), 2.6, 2.6)
        small = QFont(self.font())
        small.setPointSizeF(8)
        p.setFont(small)
        p.setPen(QColor(look["muted"]))
        p.drawText(QRectF(self.width() - 34, cy + 1, 32, 13), Qt.AlignRight,
                   "Mx")
        p.drawText(QRectF(cx + 4, 6, 30, 13), Qt.AlignLeft, "My")
        p.drawText(QRectF(0, self.height() - 16, self.width(), 14),
                   Qt.AlignCenter, self.words)
