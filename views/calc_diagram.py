# SPDX-License-Identifier: GPL-3.0-or-later
"""The forces along a line of beams or up a column, drawn: a curve for one
case or combination, the least and the most of an envelope; a bending moment
on the side it pulls, as it is drawn in Brazil. What there is under the mouse
is told. The same over the model: :func:`over_model`."""
from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QSizePolicy, QWidget

from core.calc_answer import MY, MZ, N, T, UX, UZ, VY, VZ
from core.i18n import tr
from core.units import localized
from views import theme

#: What can be drawn: its name, the column of :data:`core.calc_answer.FORCES`,
#: its unit, what a metre or a kN is of it, the places, and which way it is
#: drawn (-1: down).
WHATS = {"moment": ("Bending moment", MY, "kNm", 1.0, 1, -1),
         "shear": ("Shear", VZ, "kN", 1.0, 1, 1),
         "torsion": ("Torsion", T, "kNm", 1.0, 1, 1),
         "axial": ("Axial force", N, "kN", 1.0, 1, 1),
         "movement": ("Movement down (elastic)", UZ, "mm", -1000.0, 1, -1),
         "moment-y": ("Moment across the depth", MY, "kNm", 1.0, 1, 1),
         "moment-z": ("Moment across the width", MZ, "kNm", 1.0, 1, 1),
         "shear-y": ("Shear along the width", VY, "kN", 1.0, 1, 1)}
BEAM = ("moment", "shear", "torsion", "axial", "movement")
COLUMN = ("axial", "moment-y", "moment-z", "shear", "shear-y")
MOST, LEAST = "#1f6feb", "#c2571a"


def amount(value: float, what: str) -> str:
    _name, _col, unit, _k, places, _way = WHATS[what]
    text = f"{value:.{places}f}"
    if float(text) == 0:
        text = f"{0:.{places}f}"
    return f"{localized(text)} {unit}"


class DiagramView(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMinimumSize(300, 190)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)
        self.what, self.upright = "moment", False
        self.x = np.zeros(0)
        #: The curves: one, or the least and the most.
        self.curves: list = []
        #: The combination at each place of each, when it is an envelope.
        self.whose: list = []
        self.marks: list = []
        self.spans: list = []
        self._at: float | None = None

    def show_line(self, of, what: str, curves, whose=(), upright=False) -> None:
        """``curves``: rows over the places of ``of`` (a
        :class:`core.calc_answer.Along`), in kN and m."""
        k = WHATS[what][3]
        self.what, self.upright = what, upright
        self.x, self.marks, self.spans = of.x, of.marks, of.spans
        self.curves = [np.asarray(c, float) * k for c in curves]
        if k < 0:
            self.curves.reverse()
        self.whose = list(whose) if k > 0 else list(whose)[::-1]
        self.setAccessibleName(f"{tr(WHATS[what][0])}: " + " / ".join(
            amount(v, what) for v in (min(c.min() for c in self.curves),
                                      max(c.max() for c in self.curves)))
            if len(self.x) else tr(WHATS[what][0]))
        self.update()

    # ---- metres and pixels ---------------------------------------------------------
    def _room(self) -> tuple:
        """Where the length begins, a metre of it, where zero is and one unit
        of the force, pixels."""
        long = max(self.x[-1] - self.x[0], 1e-6)
        low = min(0.0, *(c.min() for c in self.curves))
        high = max(0.0, *(c.max() for c in self.curves))
        size = max(high - low, 1e-6)
        way = WHATS[self.what][5]
        if self.upright:
            along, across = self.height() - 50, self.width() - 170
            unit = across / size
            return 25.0, along / long, 85 - low * unit, unit
        along, across = self.width() - 60, self.height() - 92
        unit = across / size
        zero = 30 + (high if way > 0 else -low) * unit
        return 30.0, along / long, zero, unit

    def _put(self, x, v) -> QPointF:
        start, metre, zero, unit = self._room()
        along = start + (x - self.x[0]) * metre
        if self.upright:
            return QPointF(zero + v * unit, self.height() - along)
        return QPointF(along, zero - WHATS[self.what][5] * v * unit)

    # ---- drawing -----------------------------------------------------------------------
    def paintEvent(self, _event) -> None:  # noqa: N802 — Qt override
        look = theme.tokens()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(look["canvas"]))
        if not len(self.x) or not self.curves:
            return
        small = QFont(self.font())
        small.setPointSizeF(8)
        p.setFont(small)
        text, muted = QColor(look["text"]), QColor(look["muted"])
        inks = [LEAST, MOST] if len(self.curves) > 1 else [MOST]
        for ink, curve in zip(inks, self.curves):
            ring = [self._put(self.x[0], 0.0), *(
                self._put(x, v) for x, v in zip(self.x, curve)),
                self._put(self.x[-1], 0.0)]
            fill = QColor(ink)
            fill.setAlpha(38)
            p.setPen(Qt.NoPen)
            p.setBrush(fill)
            p.drawPolygon(QPolygonF(ring))
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(ink), 1.6))
            p.drawPolyline(QPolygonF(ring[1:-1]))
        p.setPen(QPen(text, 2.4))
        p.drawLine(self._put(self.x[0], 0.0), self._put(self.x[-1], 0.0))
        self._marks(p, text, muted, look)
        self._told(p, inks, look)
        self._mouse(p, inks, look)

    def _marks(self, p, text, muted, look) -> None:
        foot = self.height() - 30
        for x, name in self.marks:
            at = self._put(x, 0.0)
            if self.upright:
                p.setPen(QPen(muted, 1, Qt.DotLine))
                p.drawLine(QPointF(60, at.y()), QPointF(
                    self.width() - 20, at.y()))
                p.setPen(muted)
                p.drawText(QRectF(4, at.y() - 16, 100, 14),
                           Qt.AlignLeft | Qt.AlignVCenter, name)
                continue
            p.setPen(QPen(muted, 1, Qt.DotLine))
            p.drawLine(QPointF(at.x(), 14), QPointF(at.x(), foot))
            p.setPen(Qt.NoPen)
            p.setBrush(text)
            p.drawPolygon(QPolygonF([at, at + QPointF(-5, 8),
                                     at + QPointF(5, 8)]))
            p.setPen(text)
            p.drawText(QRectF(at.x() - 40, 0, 80, 14), Qt.AlignCenter, name)
        p.setPen(muted)
        for a, b, _both in self.spans:
            size = f"{localized(f'{b - a:.2f}')} m"
            if self.upright:
                y = (self._put(a, 0).y() + self._put(b, 0).y()) / 2
                p.drawText(QRectF(4, y - 7, 60, 14), Qt.AlignLeft
                           | Qt.AlignVCenter, size)
            else:
                u, v = self._put(a, 0).x(), self._put(b, 0).x()
                p.drawLine(QPointF(u + 2, foot + 8), QPointF(v - 2, foot + 8))
                p.drawText(QRectF(u, foot + 10, v - u, 16), Qt.AlignCenter,
                           size)

    def _told(self, p, inks, look) -> None:
        """The most and the least of each span, by their places, none over
        another."""
        said: list = []
        top = max(max(abs(c).max() for c in self.curves), 1e-9)
        for ink, curve, way in zip(inks, self.curves, (
                (1,) if len(inks) > 1 else ()) + (0,)):
            for a, b, _both in self.spans or [(self.x[0], self.x[-1], True)]:
                here = np.flatnonzero((self.x >= a - 1e-6)
                                      & (self.x <= b + 1e-6))
                if not len(here):
                    continue
                part = curve[here]
                ks = {int(part.argmin()), int(part.argmax()), 0,
                      len(here) - 1}
                for k in sorted(ks, key=lambda k: -abs(part[k])):
                    if abs(part[k]) < .02 * top:
                        continue
                    at = self._put(self.x[here[k]], part[k])
                    words = amount(part[k], self.what).rsplit(" ", 1)[0]
                    wide = p.fontMetrics().horizontalAdvance(words) + 6
                    if self.upright:
                        box = QRectF(at.x() + (4 if part[k] >= 0
                                               else -wide - 4),
                                     at.y() - 7, wide, 14)
                    else:
                        down = (part[k] > 0) == (WHATS[self.what][5] < 0)
                        box = QRectF(at.x() - wide / 2, at.y() + (
                            2 if down else -16), wide, 14)
                    box.moveLeft(min(max(box.left(), 2),
                                     self.width() - wide - 2))
                    if any(box.intersects(o) for o in said):
                        continue
                    said.append(box)
                    halo = QColor(look["canvas"])
                    halo.setAlpha(205)
                    p.fillRect(box, halo)
                    p.setPen(QColor(ink))
                    p.drawText(box, Qt.AlignCenter, words)

    def _mouse(self, p, inks, look) -> None:
        if self._at is None:
            return
        x = min(max(self._at, float(self.x[0])), float(self.x[-1]))
        k = int(np.abs(self.x - x).argmin())
        x = float(self.x[k])
        a = self._put(x, 0.0)
        p.setPen(QPen(QColor(look["muted"]), 1, Qt.DashLine))
        if self.upright:
            p.drawLine(QPointF(60, a.y()), QPointF(self.width() - 10, a.y()))
        else:
            p.drawLine(QPointF(a.x(), 14), QPointF(a.x(), self.height() - 30))
        start = next((s for s in self.spans
                      if s[0] - 1e-6 <= x <= s[1] + 1e-6), (0.0, 0.0, True))[0]
        lines = [f"{localized(f'{x - start:.2f}')} m"]
        for n, curve in enumerate(self.curves):
            whose = f" · {self.whose[n][k]}" if n < len(self.whose) else ""
            lines.append(amount(curve[k], self.what) + whose)
        wide = max(p.fontMetrics().horizontalAdvance(t) for t in lines) + 14
        box = QRectF(min(a.x() + 10, self.width() - wide - 4), min(
            max(a.y() - 60, 16), self.height() - 15 * len(lines) - 40), wide,
            15 * len(lines) + 6)
        p.setPen(QPen(QColor(look["line_strong"]), 1))
        p.setBrush(QColor(look["panel"]))
        p.drawRoundedRect(box, 4, 4)
        for n, words in enumerate(lines):
            p.setPen(QColor(look["text"]) if not n else QColor(inks[n - 1]))
            p.drawText(QRectF(box.left() + 7, box.top() + 3 + 15 * n, wide,
                              15), Qt.AlignLeft | Qt.AlignVCenter, words)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 — Qt override
        if len(self.x) and self.curves:
            start, metre, _zero, _unit = self._room()
            at = event.position()
            along = self.height() - at.y() if self.upright else at.x()
            self._at = (along - start) / metre + float(self.x[0])
            self.update()

    def leaveEvent(self, _event) -> None:  # noqa: N802 — Qt override
        self._at = None
        self.update()


class Shown:
    """Lines and words over the model: ``lines`` of ``(stretches (K, 2, 3),
    colour, width)`` and ``words`` of ``(place, text, colour)``, metres."""

    def __init__(self, lines=(), words=()) -> None:
        self.lines, self.words = list(lines), list(words)

    def paint(self, painter: QPainter, project) -> None:
        """``project``: places to ``(x, y, whether it is in front)``."""
        from PySide6.QtCore import QLineF
        painter.save()
        for rows, ink, wide in self.lines:
            if not len(rows):
                continue
            x, y, front = project(rows.reshape(-1, 3))
            keep = front.reshape(-1, 2).all(1)
            flat = np.stack([x, y], 1).reshape(-1, 4)[keep]
            painter.setPen(QPen(QColor(ink), wide))
            painter.drawLines([QLineF(*r) for r in flat.tolist()])
        small = QFont(painter.font())
        small.setPointSizeF(8)
        painter.setFont(small)
        if self.words:
            x, y, front = project(np.array([w[0] for w in self.words]))
            seen: list = []
            for (_at, words, ink), u, v, there in zip(self.words, x, y,
                                                      front):
                wide = painter.fontMetrics().horizontalAdvance(words) + 6
                box = QRectF(u - wide / 2, v - 7, wide, 14)
                if not there or any(box.intersects(o) for o in seen):
                    continue
                seen.append(box)
                painter.fillRect(box, QColor(255, 255, 255, 190))
                painter.setPen(QColor(ink))
                painter.drawText(box, Qt.AlignCenter, words)
        painter.restore()


def one_sign(curves, signs) -> list:
    """The curves with what is above zero, under it, or all of it."""
    if len(signs) != 1:
        return list(curves)
    cut = np.maximum if "+" in signs else np.minimum
    return [cut(c, 0.0) for c in curves]


def over_model(s, answer, storey: str, what: str, which, kind: str,
               upright: bool = False, metre: float = 0.0,
               signs=("-", "+")) -> Shown:
    """The diagram ``what`` on the beams of a storey, or (``upright``) on the
    columns that come up to it, in the model: under ``which`` (see
    :meth:`core.calc_answer.Answer.summed`), or of the envelope of ``kind``
    when it is None. ``metre``: how high one of its unit is, m; 0: the
    greatest a metre high."""
    _name, col, _unit, k, _places, way = WHATS[what]
    found = []
    if upright:
        for stack in s.stacks:
            for lift in answer.lifts(stack):
                if lift.storey == storey:
                    of = answer.lift(lift)
                    b = s.bars[lift.bar]
                    of.bar = np.array([b.id] * len(of.x))
                    found.append(of)
    else:
        found = [answer.line(line) for line in s.lines
                 if line.storey == storey]
    base, tips, values, turns = [], [], [], []
    ways = {c.id: np.array([[math.cos(c.turn), math.sin(c.turn), 0.0],
                            [-math.sin(c.turn), math.cos(c.turn), 0.0]])
            for c in s.read.columns} if upright else {}
    for of in found:
        if which is None:
            low, high, _i, _j = answer.envelope(of, col, kind)
            curves = [low * k, high * k]
        else:
            curves = [answer.summed(of, which)[:, col] * k]
        at = _places_of(s, of, upright)
        for n, c in enumerate(one_sign(curves, signs)):
            base.append(at)
            values.append(c)
            tips.append(n if len(curves) > 1 else 1)
            # Across its width and across its depth.
            turns.append(ways.get(s.bars[of.bar[0]].piece))
    most = max((abs(v).max() for v in values), default=0.0)
    if most < 1e-9:
        return Shown()
    lines: dict = {LEAST: [], MOST: []}
    words = []
    for at, v, n, turn in zip(base, values, tips, turns):
        ink = MOST if n else LEAST
        if upright:
            side = turn[int(what not in ("moment-z", "shear-y"))]
        else:
            side = np.array([0.0, 0.0, float(way)])
        tip = at + side * (v * (metre or 1 / most))[:, None]
        lines[ink] += [np.stack([tip[:-1], tip[1:]], 1),
                       np.stack([at, tip], 1)[::2]]
        for i in {int(v.argmin()), int(v.argmax())}:
            if abs(v[i]) > .05 * most:
                words.append((abs(v[i]), tip[i], amount(v[i], what), ink))
    words.sort(key=lambda w: -w[0])
    return Shown([(np.concatenate(rows), ink, 1.4) for ink, rows in
                  lines.items() if rows], [w[1:] for w in words[:150]])


def deformed(s, answer, which: str, times: float = 0.0, storey: str = ""
             ) -> tuple[Shown, float, list]:
    """The structure as it moves under a case or a combination, ``times`` as
    much (0: the greatest a twentieth of its size), over where it was; how
    many times, and of each storey how far it goes down and aside, m."""
    from core.calc_plans import meshed
    kind, _, rest = which.partition(":")
    if kind == "case":
        rows = np.array([float(i == rest) for i in answer.order])
    else:
        kind, _, name = rest.partition(":")
        found, all_ = answer.combos(kind)
        rows = all_[next(k for k, c in enumerate(found) if c.id == name)]
    ups = {m["id"]: m.get("up") for m in s.model["members"]}
    parts, moved = [], {st.key: [0.0, 0.0] for st in s.storeys}

    def told(key, d) -> None:
        if key in moved:
            moved[key][0] = max(moved[key][0], float(-d[:, 2].min()))
            moved[key][1] = max(moved[key][1], float(np.hypot(
                d[:, 0], d[:, 1]).max()))
    for b in s.bars.values():
        if storey and b.storey != storey:
            continue
        p, q = np.array(s.nodes[b.i]), np.array(s.nodes[b.j])
        long = np.linalg.norm(q - p)
        x, f = answer.bar(b.id)
        d = np.tensordot(rows, f, 1)[:, UX:UZ + 1] @ _axes(
            (q - p) / long, ups.get(b.id))
        parts.append((p + x[:, None] * (q - p) / long, d, None))
        told(b.storey, d)
    for k, row in enumerate(s.model["slabs"]):
        panel = next((p for p in s.panels if p.id == row["id"]), None)
        on = np.unique(answer.of[answer.of[:, 0] == k, 1])
        if panel is None or not len(on) or storey and panel.storey != storey:
            continue
        at, d = answer.points[on], np.zeros((len(on), 3))
        d[:, 2] = rows @ answer.down[:, on]
        told(panel.storey, d)
        flat, n, three = meshed(at[:, :2], np.arange(len(on), dtype=float),
                                panel.area)
        pick = np.round(n).astype(int)
        edges = np.unique(np.sort(np.concatenate([
            three[:, [0, 1]], three[:, [1, 2]], three[:, [2, 0]]]), 1),
            axis=0) if len(three) else np.zeros((0, 2), int)
        parts.append((at[pick], d[pick], edges))
    most = max((float(np.linalg.norm(d, axis=1).max()) for _p, d, _e in parts),
               default=0.0)
    if most < 1e-9:
        return Shown(), 0.0, moved
    every = np.concatenate([p for p, _d, _e in parts])
    times = times or _round_down(np.ptp(every, 0).max() / 20 / most)
    still, bars, mesh, words = [], [], [], []
    for at, d, edges in parts:
        tip = at + d * times
        if edges is None:
            still.append(np.stack([at[[0]], at[[-1]]], 1))
            bars.append(np.stack([tip[:-1], tip[1:]], 1))
        else:
            mesh.append(tip[edges])
        k = int(np.linalg.norm(d, axis=1).argmax())
        size = float(np.linalg.norm(d[k]))
        if size > .25 * most:
            words.append((size, tip[k], localized(f"{size * 1000:.1f}")
                          + " mm", MOST))
    words.sort(key=lambda w: -w[0])
    return Shown([(np.concatenate(r), ink, wide) for r, ink, wide in (
        (still, "#9aa3ab", .8), (mesh, "#8fb4ea", .7), (bars, MOST, 1.8))
        if r], [w[1:] for w in words[:60]]), times, moved


def _round_down(v: float) -> float:
    """To 1, 2 or 5 of its tens."""
    ten = 10.0 ** math.floor(math.log10(max(v, 1e-9)))
    return ten * next(k for k in (5, 2, 1) if v / ten >= k - 1e-9)


def _axes(way, up=None) -> np.ndarray:
    """The axes of a bar in those of the model, as the analysis has them
    (rust/ingetrazo_calc/src/element.rs)."""
    near = np.array(up if up is not None and np.linalg.norm(np.cross(
        up, way)) > 1e-6 else (0.0, 1.0, 0.0) if abs(way[2]) > .999 else (
            0.0, 0.0, 1.0), float)
    z = near - way * (near @ way)
    z = z / np.linalg.norm(z)
    return np.array([way, np.cross(z, way), z])


def _places_of(s, of, upright: bool) -> np.ndarray:
    """Where in the model each place along a line is."""
    if upright:
        b = s.bars[of.bar[0]]
        p, q = np.array(s.nodes[b.i]), np.array(s.nodes[b.j])
        z = (of.x - p[2]) / max(q[2] - p[2], 1e-9)
        return p + (q - p) * z[:, None]
    out = np.zeros((len(of.x), 3))
    start, k = 0.0, 0
    names = of.bar
    while k < len(names):
        end = k
        while end < len(names) and names[end] == names[k]:
            end += 1
        b = s.bars[names[k]]
        p, q = np.array(s.nodes[b.i]), np.array(s.nodes[b.j])
        if k and np.linalg.norm(q - out[k - 1]) < np.linalg.norm(
                p - out[k - 1]):
            p, q = q, p
        elif not k and of.turned:
            p, q = q, p
        long = np.linalg.norm(q - p)
        out[k:end] = p + (q - p) * ((of.x[k:end] - start) / long)[:, None]
        start, k = start + long, end
    return out
